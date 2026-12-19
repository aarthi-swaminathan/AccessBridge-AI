"""LIVE integration tests against a real local Ollama model. Skipped unless ACCESSBRIDGE_LIVE=1.

  $env:ACCESSBRIDGE_LIVE='1'; python -m unittest tests.live.test_live_ollama -v
"""
import os
import unittest

from backend import agent, config, llm, store
from tests.helpers import StoreTest, snapshot

LIVE = os.environ.get('ACCESSBRIDGE_LIVE') == '1'
MODEL = os.environ.get('ACCESSBRIDGE_MODEL', config.DEFAULT_MODEL)


@unittest.skipUnless(LIVE, 'set ACCESSBRIDGE_LIVE=1 to run live model tests')
class LiveOllamaTests(StoreTest):
    def run_live(self, mode, question, snap='demo_form', thread=None):
        page = snapshot(snap)
        t, r = store.start(thread, mode, question, page['origin'], model=MODEL)
        agent.execute(t, r, mode, question, page, model=MODEL)
        return t, store.get(r)

    def test_model_available_with_tools(self):
        models = {m['name']: m for m in llm.list_models()}
        self.assertIn(MODEL, models)
        self.assertTrue(models[MODEL]['tools'])

    def test_audit_run_is_agentic_and_grounded(self):
        _, r = self.run_live('audit', 'Audit https://example.com/form for accessibility.')
        self.assertEqual(r['status'], 'completed', r['answer'])
        self.assertGreaterEqual(r['llm_calls'], 2)
        tools_used = [e['data']['tool'] for e in r['events'] if e['kind'] == 'tool_result']
        self.assertTrue(tools_used)
        final = next(e['data'] for e in r['events'] if e['kind'] == 'final_answer')
        self.assertEqual(final['grounding']['unverified_element_ids'], [])

    def test_assist_follow_up_keeps_thread(self):
        t, r1 = self.run_live('assist', 'Which fields are required?')
        self.assertEqual(r1['status'], 'completed', r1['answer'])
        t2, r2 = self.run_live('assist', 'Which file type can I upload?', thread=t)
        self.assertEqual(t, t2)
        self.assertNotEqual(r1['run_id'], r2['run_id'])
        self.assertEqual(r2['status'], 'completed', r2['answer'])
        first_call = next(e['data'] for e in r2['events'] if e['kind'] == 'llm_call')
        self.assertTrue(any(m['role'] == 'tool' for m in first_call['messages']))  # history carried


if __name__ == '__main__':
    unittest.main()
