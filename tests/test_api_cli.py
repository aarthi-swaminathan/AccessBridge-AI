"""FastAPI and CLI against the same store, with a MOCK model (no Ollama needed)."""
import contextlib
import io
import os
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

TMP = tempfile.mkdtemp()
os.environ['ACCESSBRIDGE_DB'] = str(Path(TMP) / 'runs.sqlite3')
os.environ['ACCESSBRIDGE_PRINT_TOKEN'] = '0'
os.environ['ACCESSBRIDGE_WARM'] = '0'

from fastapi.testclient import TestClient  # noqa: E402

from backend import agent, cli, store  # noqa: E402
from tests.helpers import PAGE, Script, call, snapshot, text  # noqa: E402

store.DB = Path(os.environ['ACCESSBRIDGE_DB'])
from backend import main  # noqa: E402


class ApiCliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(main.app)
        cls.h = {'X-AccessBridge-Token': main.TOKEN}

    def start_and_wait(self, script, **body):
        real = agent.execute
        with mock.patch.object(agent, 'execute', lambda *a: real(*a, model_call=script)):
            r = self.client.post('/runs', headers=self.h, json={'mode': 'audit', 'question': 'Audit', 'page': snapshot('demo_form'), **body})
            self.assertEqual(r.status_code, 200, r.text)
            ids = r.json()
            for _ in range(100):
                run = self.client.get('/runs/' + ids['run_id'], headers=self.h).json()
                if run['status'] not in ('queued', 'running'):
                    return ids, run
                time.sleep(0.05)
        self.fail('run did not finish')

    def test_auth_required(self):
        self.assertEqual(self.client.get('/threads').status_code, 401)
        self.assertEqual(self.client.get('/ping').status_code, 200)

    def test_run_lifecycle_reports_and_cli(self):
        ids, run = self.start_and_wait(Script(call('audit_accessibility'), call('consolidate_report'), text('C2 has no label; C4 is not keyboard reachable.')))
        self.assertEqual(run['status'], 'completed')
        rid = ids['run_id']
        self.assertEqual(self.client.get(f'/runs/{rid}?after=3', headers=self.h).json()['events'][0]['step'], 4)
        rep = self.client.get(f'/runs/{rid}/report', headers=self.h).json()
        self.assertGreater(len(rep['issues']), 0)
        self.assertIn('category', self.client.get(f'/runs/{rid}/report?format=csv', headers=self.h).text)
        self.assertIn('<table>', self.client.get(f'/runs/{rid}/report?format=html', headers=self.h).text)
        self.assertIn('## Final response', self.client.get(f'/runs/{rid}/report?format=md', headers=self.h).text)
        self.assertIn('step_id', self.client.get(f'/runs/{rid}/csv', headers=self.h).text)
        self.assertEqual(self.client.get('/stats', headers=self.h).json()['by_status'].get('completed', 0) >= 1, True)
        self.assertTrue(self.client.get('/threads?q=' + ids['thread_id'][:10], headers=self.h).json())
        self.assertEqual(len(self.client.get('/tools', headers=self.h).json()), 6)
        # follow-up keeps the thread, new run ID
        ids2, run2 = self.start_and_wait(Script(call('compare_audits'), text('Same issues as before.')), thread_id=ids['thread_id'])
        self.assertEqual(ids2['thread_id'], ids['thread_id'])
        self.assertNotEqual(ids2['run_id'], rid)
        self.assertEqual(self.client.post('/runs', headers=self.h, json={'mode': 'audit', 'question': 'x', 'page': PAGE, 'thread_id': 'TH-nope'}).status_code, 404)
        # CLI reads the same store
        for argv in (['threads', 'list'], ['thread', 'show', ids['thread_id']], ['runs', 'list'], ['run', 'status', rid],
                     ['run', 'show', rid], ['run', 'tools', rid], ['run', 'messages', rid], ['run', 'errors', rid],
                     ['run', 'export', rid, '--format', 'md'], ['run', 'export', rid, '--format', 'csv'], ['search', 'Audit'],
                     ['errors'], ['stats']):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(cli.main(argv), 0)
            self.assertTrue(buf.getvalue().strip(), argv)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cli.main(['run', 'show', rid])
        self.assertIn('audit_accessibility', buf.getvalue())
        self.assertIn('STEP-', buf.getvalue())

    def test_migration_preserves_old_database(self):
        old = Path(TMP) / 'legacy.sqlite3'
        with sqlite3.connect(old) as c:
            c.executescript('''CREATE TABLE threads(id TEXT PRIMARY KEY,created TEXT NOT NULL);
            CREATE TABLE runs(id TEXT PRIMARY KEY,thread_id TEXT NOT NULL,mode TEXT NOT NULL,status TEXT NOT NULL,question TEXT,answer TEXT,created TEXT,origin TEXT);
            CREATE TABLE events(run_id TEXT,step INTEGER,time TEXT,kind TEXT,data TEXT,PRIMARY KEY(run_id,step));
            INSERT INTO threads VALUES('TH-old','2026-01-01T00:00:00+00:00');
            INSERT INTO runs VALUES('RUN-0123456789ab','TH-old','audit','completed','q','a','2026-01-01T00:00:00+00:00','o');
            INSERT INTO events VALUES('RUN-0123456789ab',1,'2026-01-01T00:00:00+00:00','tool_result','{"tool":"audit_accessibility","result":{"issues":[]}}');''')
        saved = store.DB
        try:
            store.DB = old
            store.init()
            r = store.get('RUN-0123456789ab')
            self.assertEqual(r['events'][0]['step_id'], 'STEP-01234567-001')
            self.assertTrue(list(Path(TMP).glob('legacy.backup-*.sqlite3')))
        finally:
            store.DB = saved


if __name__ == '__main__':
    unittest.main()
