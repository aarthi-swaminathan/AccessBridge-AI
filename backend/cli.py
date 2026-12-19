"""AccessBridge execution tracker (CLI). Reads the same SQLite store as the extension and dashboard.

Examples:
  python -m backend.cli threads list [--search TEXT]
  python -m backend.cli thread show TH-...
  python -m backend.cli runs list [--status failed] [--search TEXT]
  python -m backend.cli run status RUN-...
  python -m backend.cli run show RUN-...            # full execution history
  python -m backend.cli run logs RUN-... [--follow] # live stream while running
  python -m backend.cli run tools RUN-...           # tool calls and results
  python -m backend.cli run messages RUN-...        # full LLM input/output per call
  python -m backend.cli run errors RUN-...          # errors and recovery attempts
  python -m backend.cli run export RUN-... --format json|csv|md [--out FILE]
  python -m backend.cli search TEXT                  # thread ID, run ID, question, answer or origin
  python -m backend.cli errors                       # errors and recoveries across all runs
  python -m backend.cli watch                        # stream every new event (all runs)
  python -m backend.cli stats
"""
import argparse
import json
import sys
import time

from . import store
from .exports import run_events_csv, run_markdown

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')


def out(data, as_json):
    if as_json or not isinstance(data, list):
        print(json.dumps(data, ensure_ascii=False, indent=2, default=str))
        return
    if not data:
        print('(none)')
        return
    cols = list(data[0].keys())
    widths = {c: min(60, max(len(c), *(len(str(r.get(c, ''))) for r in data))) for c in cols}
    print('  '.join(c.ljust(widths[c]) for c in cols))
    print('  '.join('-' * widths[c] for c in cols))
    for r in data:
        print('  '.join(str(r.get(c, '') if r.get(c) is not None else '')[:widths[c]].ljust(widths[c]) for c in cols))


def summarize(e):
    d, k = e['data'], e['kind']
    if k == 'llm_call':
        return f"LLM call #{d['llm_call']} ({d['phase']}) with {d['message_count']} messages"
    if k == 'llm_response':
        calls = ', '.join(c['name'] for c in d['tool_calls'])
        return f"LLM → {'tools: ' + calls if calls else 'text: ' + (d.get('content') or '(empty)')[:100]}  {d.get('usage', '')}"
    if k == 'tool_call':
        w = f"  ⚠ {'; '.join(d['normalization_warnings'])[:120]}" if d.get('normalization_warnings') else ''
        return f"{d['tool']} original={json.dumps(d.get('original_arguments'))} normalized={json.dumps(d.get('normalized_arguments'))}{w}"
    if k == 'tool_result':
        r = d['result']
        extra = r.get('message') or (f"{r.get('issue_count')} issues" if 'issue_count' in r else ', '.join(list(r)[:6]))
        return f"{d['tool']} → {r.get('status')}: {extra}"
    if k == 'final_answer':
        return 'FINAL: ' + d['answer'][:160].replace('\n', ' ')
    return json.dumps(d, ensure_ascii=False)[:180]


def print_event(e, run_id=None):
    prefix = f"{run_id[:12]}… " if run_id else ''
    dur = f" ({e['duration_ms']} ms)" if e.get('duration_ms') else ''
    print(f"{prefix}{e['step_id']}  {e['time'][11:23]}  {e['kind']:<13}{dur}  {summarize(e)}", flush=True)


def need_run(p, run_id):
    if not run_id:
        p.error('A run ID is required.')
    r = store.get(run_id)
    if not r:
        p.error(f'Run not found: {run_id}')
    return r


def main(argv=None):
    p = argparse.ArgumentParser(prog='python -m backend.cli', description='AccessBridge execution tracker',
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    p.add_argument('entity', choices=['threads', 'thread', 'runs', 'run', 'search', 'errors', 'watch', 'stats'])
    p.add_argument('action', nargs='?')
    p.add_argument('id', nargs='?')
    p.add_argument('--follow', action='store_true', help='stream events until the run finishes')
    p.add_argument('--format', choices=['json', 'csv', 'md'], default='json')
    p.add_argument('--out', help='write an export to this file')
    p.add_argument('--status', help='filter runs by status')
    p.add_argument('--search', help='filter by text')
    p.add_argument('--limit', type=int, default=30)
    p.add_argument('--json', action='store_true', help='print raw JSON')
    a = p.parse_args(argv)
    store.init()

    if a.entity == 'threads':
        rows = store.threads(query=a.search, limit=a.limit)
        out([{'thread_id': r['thread_id'], 'runs': r['runs'], 'last_status': r['last_status'],
              'last_activity': (r['last_activity'] or '')[:19], 'first_question': r['first_question']} for r in rows] if not a.json else rows, a.json)
    elif a.entity == 'thread':
        tid = a.id or a.action
        rows = store.thread_runs(tid)
        if not rows:
            p.error(f'Thread not found or empty: {tid}')
        out([{'run_id': r['run_id'], 'status': r['status'], 'mode': r['mode'], 'model': r.get('model'),
              'steps': len(r['events']), 'created': r['created'][:19], 'question': r['question']} for r in rows] if not a.json else rows, a.json)
    elif a.entity == 'runs':
        rows = store.runs(status=a.status, limit=a.limit, query=a.search)
        out([{k: r.get(k) for k in ('run_id', 'thread_id', 'status', 'mode', 'model', 'llm_calls', 'tool_calls', 'duration_ms', 'question')} for r in rows] if not a.json else rows, a.json)
    elif a.entity == 'search':
        term = a.action or a.search
        if not term:
            p.error('search needs a text, thread ID or run ID')
        rows = store.runs(query=term, limit=a.limit)
        out([{k: r.get(k) for k in ('run_id', 'thread_id', 'status', 'mode', 'created', 'question')} for r in rows], a.json)
    elif a.entity == 'errors':
        rows = store.events_of_kind(('error', 'recovery', 'run_failed'), limit=a.limit)
        out([{'run_id': r['run_id'], 'step_id': r['step_id'], 'time': r['time'][:19], 'kind': r['kind'],
              'detail': json.dumps(r['data'], ensure_ascii=False)[:120]} for r in rows], a.json)
    elif a.entity == 'stats':
        out(store.stats(), True)
    elif a.entity == 'watch':
        print('Streaming new events from all runs (Ctrl+C to stop)…', flush=True)
        since = store.now()
        try:
            while True:
                for e in store.recent_events(since):
                    print_event(e, e['run_id'])
                    since = e['time']
                time.sleep(1)
        except KeyboardInterrupt:
            return
    elif a.entity == 'run':
        action, run_id = a.action, a.id
        r = need_run(p, run_id)
        if action == 'status':
            last = r['events'][-1] if r['events'] else None
            out({k: r.get(k) for k in ('run_id', 'thread_id', 'status', 'mode', 'model', 'language', 'created', 'finished',
                                        'duration_ms', 'llm_calls', 'tool_calls', 'error')} |
                {'steps': len(r['events']), 'last_event': last and f"{last['step_id']} {last['kind']}"}, True)
        elif action in ('logs', 'show'):
            if action == 'show':
                print(f"Thread {r['thread_id']}\nRun    {r['run_id']}  [{r['status']}] {r['mode']} · {r.get('model')}\nAsk    {r['question']}\n")
            seen = 0
            while True:
                r = store.get(run_id)
                for e in r['events'][seen:]:
                    print_event(e)
                seen = len(r['events'])
                if not a.follow or r['status'] not in store.ACTIVE:
                    break
                time.sleep(1)
            if action == 'show' or a.follow:
                print(f"\nStatus: {r['status']}\n{r['answer']}")
        elif action == 'tools':
            for e in r['events']:
                if e['kind'] in ('tool_call', 'tool_result'):
                    print(f"--- {e['step_id']} {e['kind']}")
                    print(json.dumps(e['data'], ensure_ascii=False, indent=2))
        elif action == 'messages':
            for e in r['events']:
                if e['kind'] in ('llm_call', 'llm_response'):
                    print(f"=== {e['step_id']} {e['kind']}")
                    print(json.dumps(e['data'], ensure_ascii=False, indent=2))
        elif action == 'errors':
            rows = [e for e in r['events'] if e['kind'] in ('error', 'recovery', 'run_failed') or
                    (e['kind'] == 'tool_result' and e['data']['result'].get('status') in ('error', 'duplicate')) or
                    (e['kind'] == 'tool_call' and (e['data'].get('normalization_warnings') or e['data'].get('rejected')))]
            for e in rows:
                print_event(e)
            if not rows:
                print('No errors or recovery attempts in this run.')
        elif action == 'export':
            text = {'json': lambda: json.dumps(r, ensure_ascii=False, indent=2), 'csv': lambda: run_events_csv(r),
                    'md': lambda: run_markdown(r)}[a.format]()
            if a.out:
                with open(a.out, 'w', encoding='utf-8', newline='') as f:
                    f.write(text)
                print(f'Wrote {a.out}')
            else:
                print(text)
        else:
            p.error('run actions: status, show, logs, tools, messages, errors, export')
    return 0


if __name__ == '__main__':
    sys.exit(main())
