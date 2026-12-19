"""Persistent execution store (SQLite) shared by the extension API, dashboard and CLI.

Thread ID  = one conversation.  Run ID = one user request.  Step ID = one event inside a run.
The schema migration is additive, so databases created by earlier versions keep their history
(a one-time backup copy is written before the first migration).
"""
import json
import os
from contextlib import contextmanager
import shutil
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

DB = Path(os.environ.get('ACCESSBRIDGE_DB', str(Path.home() / '.accessbridge' / 'runs.sqlite3')))

RUN_COLUMNS = {'model': 'TEXT', 'language': 'TEXT', 'finished': 'TEXT', 'duration_ms': 'INTEGER', 'error': 'TEXT',
               'llm_calls': 'INTEGER DEFAULT 0', 'tool_calls': 'INTEGER DEFAULT 0', 'monitor': 'INTEGER DEFAULT 0'}
EVENT_COLUMNS = {'step_id': 'TEXT', 'duration_ms': 'INTEGER'}
ACTIVE = ('queued', 'running')


def now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


def new_thread_id():
    return 'TH-' + uuid.uuid4().hex


def new_run_id():
    return 'RUN-' + uuid.uuid4().hex


def step_id(run, step):
    return f'STEP-{run[4:12]}-{step:03d}'


@contextmanager
def conn():
    """Open, commit (or roll back) and always close a connection."""
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB, timeout=15)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    except BaseException:
        c.rollback()
        raise
    finally:
        c.close()


def init():
    with conn() as c:
        c.executescript('''PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS threads(id TEXT PRIMARY KEY,created TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,thread_id TEXT NOT NULL,mode TEXT NOT NULL,status TEXT NOT NULL,question TEXT,answer TEXT,created TEXT,origin TEXT);
        CREATE TABLE IF NOT EXISTS events(run_id TEXT,step INTEGER,time TEXT,kind TEXT,data TEXT,PRIMARY KEY(run_id,step));''')
        missing = {t: {k: v for k, v in cols.items() if k not in _columns(c, t)}
                   for t, cols in (('runs', RUN_COLUMNS), ('events', EVENT_COLUMNS))}
    if any(missing.values()):
        has_data = False
        with conn() as c:
            has_data = c.execute('SELECT COUNT(*) FROM runs').fetchone()[0] > 0
        if has_data:
            backup = DB.with_name(DB.stem + '.backup-' + datetime.now().strftime('%Y%m%d-%H%M%S') + DB.suffix)
            dst = sqlite3.connect(backup)
            try:
                with conn() as src:
                    src.backup(dst)
            finally:
                dst.close()
        with conn() as c:
            for table, cols in missing.items():
                for name, decl in cols.items():
                    c.execute(f'ALTER TABLE {table} ADD COLUMN {name} {decl}')
    with conn() as c:
        c.execute('CREATE INDEX IF NOT EXISTS runs_thread ON runs(thread_id, created)')
        c.execute('UPDATE events SET step_id = ? || substr(run_id,5,8) || ? || printf("%03d", step) WHERE step_id IS NULL',
                  ('STEP-', '-'))


def _columns(c, table):
    return {r[1] for r in c.execute(f'PRAGMA table_info({table})')}


def thread_exists(thread):
    with conn() as c:
        return c.execute('SELECT 1 FROM threads WHERE id=?', (thread,)).fetchone() is not None


def start(thread, mode, question, origin, model=None, language='English', monitor=False):
    """Create a run. A follow-up passes its thread ID; a new conversation passes None."""
    from . import redact
    thread = thread or new_thread_id()
    run = new_run_id()
    question = redact.text(question)
    with conn() as c:
        c.execute('BEGIN IMMEDIATE')
        if c.execute(f"SELECT 1 FROM runs WHERE thread_id=? AND status IN {ACTIVE}", (thread,)).fetchone():
            raise ValueError('This conversation already has an active run. Wait for it to finish.')
        c.execute('INSERT OR IGNORE INTO threads VALUES (?,?)', (thread, now()))
        c.execute('INSERT INTO runs(id,thread_id,mode,status,question,answer,created,origin,model,language,monitor) '
                  'VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                  (run, thread, mode, 'queued', question, '', now(), origin, model, language, int(bool(monitor))))
    return thread, run


def event(run, kind, data, duration_ms=None):
    """Append one execution event; returns its Step ID."""
    with conn() as c:
        c.execute('BEGIN IMMEDIATE')
        step = c.execute('SELECT COALESCE(MAX(step),0)+1 FROM events WHERE run_id=?', (run,)).fetchone()[0]
        sid = step_id(run, step)
        c.execute('INSERT INTO events(run_id,step,time,kind,data,step_id,duration_ms) VALUES (?,?,?,?,?,?,?)',
                  (run, step, now(), kind, json.dumps(data, ensure_ascii=False, default=str), sid, duration_ms))
        if kind == 'llm_response':
            c.execute('UPDATE runs SET llm_calls=COALESCE(llm_calls,0)+1 WHERE id=?', (run,))
        elif kind == 'tool_result':
            c.execute('UPDATE runs SET tool_calls=COALESCE(tool_calls,0)+1 WHERE id=?', (run,))
    return sid


def set_status(run, status):
    with conn() as c:
        c.execute('UPDATE runs SET status=? WHERE id=?', (status, run))


def finish(run, status, answer='', error=None):
    with conn() as c:
        row = c.execute('SELECT created FROM runs WHERE id=?', (run,)).fetchone()
        dur = None
        if row and row['created']:
            dur = round((datetime.now(timezone.utc) - datetime.fromisoformat(row['created'])).total_seconds() * 1000)
        c.execute('UPDATE runs SET status=?,answer=?,error=?,finished=?,duration_ms=? WHERE id=?',
                  (status, answer, error, now(), dur, run))


def _event_dict(e):
    return {'step': e['step'], 'step_id': e['step_id'] or step_id(e['run_id'], e['step']), 'time': e['time'],
            'kind': e['kind'], 'duration_ms': e['duration_ms'], 'data': json.loads(e['data'])}


def _run_dict(r):
    d = dict(r)
    d['run_id'] = d.pop('id')
    d['monitor'] = bool(d.get('monitor'))
    return d


def get(run, after=0):
    with conn() as c:
        r = c.execute('SELECT * FROM runs WHERE id=?', (run,)).fetchone()
        if not r:
            return None
        d = _run_dict(r)
        d['events'] = [_event_dict(e) for e in c.execute(
            'SELECT * FROM events WHERE run_id=? AND step>? ORDER BY step', (run, after))]
        return d


def threads(query=None, limit=200):
    sql = ('SELECT t.id AS thread_id, t.created, COUNT(r.id) AS runs, MAX(r.created) AS last_activity, '
           '(SELECT question FROM runs WHERE thread_id=t.id ORDER BY created LIMIT 1) AS first_question, '
           '(SELECT status FROM runs WHERE thread_id=t.id ORDER BY created DESC LIMIT 1) AS last_status '
           'FROM threads t LEFT JOIN runs r ON r.thread_id=t.id ')
    args = []
    if query:
        sql += 'WHERE t.id LIKE ? OR t.id IN (SELECT thread_id FROM runs WHERE id LIKE ? OR question LIKE ? OR origin LIKE ?) '
        args = [f'%{query}%'] * 4
    sql += 'GROUP BY t.id ORDER BY COALESCE(MAX(r.created), t.created) DESC LIMIT ?'
    with conn() as c:
        return [dict(r) for r in c.execute(sql, args + [limit])]


def runs(status=None, limit=50, query=None):
    sql, args = 'SELECT * FROM runs WHERE 1=1', []
    if status:
        sql += ' AND status=?'
        args.append(status)
    if query:
        sql += ' AND (id LIKE ? OR thread_id LIKE ? OR question LIKE ? OR answer LIKE ? OR origin LIKE ?)'
        args += [f'%{query}%'] * 5
    sql += ' ORDER BY created DESC LIMIT ?'
    with conn() as c:
        return [_run_dict(r) for r in c.execute(sql, args + [limit])]


def thread_runs(thread):
    with conn() as c:
        ids = [r[0] for r in c.execute('SELECT id FROM runs WHERE thread_id=? ORDER BY created', (thread,))]
    return [get(i) for i in ids]


def preceding(thread, run):
    """Finished runs earlier in the same thread (the conversation context for a follow-up)."""
    return [r for r in thread_runs(thread) if r['run_id'] != run and r['status'] not in ACTIVE]


def events_of_kind(kinds, run=None, limit=500):
    sql = f"SELECT * FROM events WHERE kind IN ({','.join('?' * len(kinds))})"
    args = list(kinds)
    if run:
        sql += ' AND run_id=?'
        args.append(run)
    sql += ' ORDER BY time DESC LIMIT ?'
    with conn() as c:
        return [{'run_id': e['run_id'], **_event_dict(e)} for e in c.execute(sql, args + [limit])]


def recent_events(since_time=None, limit=200):
    sql, args = 'SELECT * FROM events', []
    if since_time:
        sql += ' WHERE time>?'
        args.append(since_time)
    sql += ' ORDER BY time, step LIMIT ?'
    with conn() as c:
        return [{'run_id': e['run_id'], **_event_dict(e)} for e in c.execute(sql, args + [limit])]


def stats():
    """Analytics computed only from recorded executions."""
    with conn() as c:
        by_status = {r[0]: r[1] for r in c.execute('SELECT status, COUNT(*) FROM runs GROUP BY status')}
        by_mode = {r[0]: r[1] for r in c.execute('SELECT mode, COUNT(*) FROM runs GROUP BY mode')}
        by_model = {r[0] or 'unknown': r[1] for r in c.execute('SELECT model, COUNT(*) FROM runs GROUP BY model')}
        avg = c.execute("SELECT AVG(duration_ms), AVG(llm_calls), AVG(tool_calls) FROM runs WHERE status='completed'").fetchone()
        tools, errors = {}, {}
        for e in c.execute("SELECT kind, data FROM events WHERE kind IN ('tool_result','error','recovery')"):
            d = json.loads(e['data'])
            if e['kind'] == 'tool_result':
                t = tools.setdefault(d.get('tool', '?'), {'calls': 0, 'errors': 0})
                t['calls'] += 1
                if (d.get('result') or {}).get('status') == 'error':
                    t['errors'] += 1
            else:
                key = d.get('type') or d.get('code') or e['kind']
                errors[key] = errors.get(key, 0) + 1
        total = sum(by_status.values())
        return {'threads': c.execute('SELECT COUNT(*) FROM threads').fetchone()[0], 'runs': total,
                'by_status': by_status, 'by_mode': by_mode, 'by_model': by_model,
                'completion_rate': round(by_status.get('completed', 0) / total, 3) if total else None,
                'avg_completed_duration_s': round(avg[0] / 1000, 1) if avg[0] else None,
                'avg_llm_calls': round(avg[1], 2) if avg[1] else None,
                'avg_tool_calls': round(avg[2], 2) if avg[2] else None,
                'tool_usage': tools, 'errors_and_recoveries': errors}


def recover():
    """Runs left active by a stopped server can never finish; mark them failed honestly."""
    with conn() as c:
        c.execute(f"UPDATE runs SET status='failed', answer='Backend stopped before this run completed.', "
                  f"error='interrupted' WHERE status IN {ACTIVE}")
