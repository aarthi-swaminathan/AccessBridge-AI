"""Agent orchestration with a scripted MOCK model. These tests do not measure live model quality."""
import unittest

from backend import agent, config, llm, store
from tests.helpers import PAGE, Script, StoreTest, call, snapshot, text


def kinds(run):
    return [e['kind'] for e in run['events']]


class AgentLoopTests(StoreTest):
    def run_agent(self, mode, script, page=PAGE, thread=None, question='Check page', **kw):
        t, r = store.start(thread, mode, question, page['origin'], model='mock')
        agent.execute(t, r, mode, question, page, model='mock', model_call=script, **kw)
        return t, r, store.get(r)

    def test_multiple_llm_calls_carry_full_history(self):
        s = Script(call('inspect_page'), call('audit_accessibility'), text('Found issues on C2 and T1.'))
        _, run_id, r = self.run_agent('audit', s)
        self.assertEqual(r['status'], 'completed')
        self.assertEqual(len(s.seen), 3)
        # call 3 sees: system, user, assistant(tool_call), tool, assistant(tool_call), tool
        self.assertEqual([m['role'] for m in s.seen[2]], ['system', 'user', 'assistant', 'tool', 'assistant', 'tool'])
        self.assertEqual(r['llm_calls'], 3)
        self.assertEqual(r['tool_calls'], 2)
        # full sanitized input is logged for every LLM call
        logged = [e for e in r['events'] if e['kind'] == 'llm_call']
        self.assertEqual(len(logged[2]['data']['messages']), 6)

    def test_dynamic_tool_selection_uses_offered_tools(self):
        def pick(messages, schemas):  # the mock chooses from whatever tools are offered
            names = [x['function']['name'] for x in schemas]
            used = [m['tool_name'] for m in messages if m['role'] == 'tool']
            nxt = [n for n in ('validate_form', 'audit_accessibility') if n in names and n not in used]
            return call(nxt[0]) if nxt else text('Done: C1 and C2 are required.')
        _, _, assist = self.run_agent('assist', Script(pick, pick))
        _, _, audit = self.run_agent('audit', Script(pick, pick, pick))
        tools_used = lambda r: [e['data']['tool'] for e in r['events'] if e['kind'] == 'tool_result']
        self.assertEqual(tools_used(assist), ['validate_form'])
        self.assertEqual(tools_used(audit), ['validate_form', 'audit_accessibility'])

    def test_invalid_arguments_are_normalized_and_recorded(self):
        s = Script(call('inspect_page', {'page': 'https://example.com/form'}), text('The form has C1 and C2.'))
        _, _, r = self.run_agent('audit', s)
        self.assertEqual(r['status'], 'completed')
        tc = next(e['data'] for e in r['events'] if e['kind'] == 'tool_call')
        self.assertEqual(tc['original_arguments'], {'page': 'https://example.com/form'})
        self.assertEqual(tc['normalized_arguments'], {})
        self.assertTrue(tc['normalization_warnings'])

    def test_unrecoverable_argument_error_returned_to_model(self):
        s = Script(call('inspect_page', {'section': 'everything'}), call('inspect_page', {'section': 'form'}), text('Fields C1, C2.'))
        _, _, r = self.run_agent('audit', s)
        self.assertEqual(r['status'], 'completed')
        err = next(e['data']['result'] for e in r['events'] if e['kind'] == 'tool_result')
        self.assertEqual(err['error_code'], 'invalid_argument')
        self.assertIn('how_to_fix', err)
        self.assertIn('invalid_argument', s.seen[1][-1]['content'])  # the model saw the error

    def test_unknown_tool_recovery(self):
        s = Script(call('browse_web', {'url': 'https://evil.example'}), call('audit_accessibility'), text('5 issues incl. T1.'))
        _, _, r = self.run_agent('audit', s)
        self.assertEqual(r['status'], 'completed')
        rejected = next(e['data'] for e in r['events'] if e['kind'] == 'tool_call')
        self.assertTrue(rejected['rejected'])

    def test_empty_response_recovery(self):
        s = Script(text(''), call('validate_form'), text('C1 and C2 are empty.'))
        _, _, r = self.run_agent('assist', s)
        self.assertEqual(r['status'], 'completed')
        self.assertIn('recovery', kinds(r))
        self.assertIn('empty', s.seen[1][-1]['content'])

    def test_answer_without_evidence_is_rejected_then_recovers(self):
        s = Script(text('Your form looks fine!'), call('validate_form'), text('C1 and C2 are required and empty.'))
        _, _, r = self.run_agent('assist', s)
        self.assertEqual(r['status'], 'completed')
        self.assertTrue(any(e['data'].get('type') == 'answer_without_evidence' for e in r['events'] if e['kind'] == 'recovery'))

    def test_never_grounded_fails_honestly(self):
        s = Script(text('a'), text('b'), text('c'))
        _, _, r = self.run_agent('assist', s)
        self.assertEqual(r['status'], 'failed')
        self.assertEqual(r['error'], 'no_evidence')
        # corrective messages replace each other instead of stacking (small models parrot stacked nudges)
        self.assertEqual(len(s.seen[1]), len(s.seen[2]))
        self.assertEqual([m['role'] for m in s.seen[2]], ['system', 'user', 'user'])

    def test_text_tool_selection_fallback(self):
        # model never emits a native tool call; on the 2nd refusal it is asked to NAME a tool and that choice runs
        s = Script(text('Looks fine.'), text('Still fine.'), text('validate_form'), text('C1 and C2 are required and empty.'))
        _, _, r = self.run_agent('assist', s)
        self.assertEqual(r['status'], 'completed')
        self.assertEqual(s.tool_sets[2], [])  # selection call offered no native tools
        rec = [e['data'] for e in r['events'] if e['kind'] == 'recovery' and e['data']['type'] == 'text_tool_selection']
        self.assertEqual(rec[0]['tool'], 'validate_form')
        self.assertIn('tool', [m['role'] for m in s.seen[3]])
        self.assertNotIn('Reply with only the name', str(s.seen[3]))

    def test_follow_up_marks_new_request(self):
        t, _, _ = self.run_agent('audit', Script(call('audit_accessibility'), text('C2 lacks a label.')))
        s = Script(call('compare_audits'), text('Nothing changed.'))
        self.run_agent('audit', s, thread=t, question='Recheck')
        self.assertIn('NEW REQUEST about the CURRENT page', s.seen[0][-1]['content'])

    def test_timeout_retry_then_success(self):
        s = Script(llm.LLMTimeout('Model call exceeded 180s'), call('validate_form'), text('C1, C2 empty.'))
        _, _, r = self.run_agent('assist', s)
        self.assertEqual(r['status'], 'completed')
        self.assertTrue(any(e['data'].get('type') == 'retry_llm_call' for e in r['events'] if e['kind'] == 'recovery'))

    def test_timeout_twice_fails_with_helpful_message(self):
        s = Script(llm.LLMTimeout('slow'), llm.LLMTimeout('slow'))
        _, _, r = self.run_agent('assist', s)
        self.assertEqual(r['status'], 'failed')
        self.assertIn('smaller model', r['answer'])

    def test_tool_failure_recovery(self):
        broken = dict(PAGE, controls='broken')
        s = Script(call('inspect_page'), call('get_page_content'), text('The page title is Practice form.'))
        _, _, r = self.run_agent('assist', s, page=broken)
        self.assertEqual(r['status'], 'completed')
        first = next(e['data']['result'] for e in r['events'] if e['kind'] == 'tool_result')
        self.assertEqual(first['error_code'], 'tool_failed')

    def test_repeated_tool_calls_detected_and_synthesized(self):
        s = Script(call('validate_form'), call('validate_form'), call('validate_form'), text('C1 and C2 are required.'))
        _, _, r = self.run_agent('assist', s)
        self.assertEqual(r['status'], 'completed')
        results = [e['data'] for e in r['events'] if e['kind'] == 'tool_result']
        self.assertEqual(sum(1 for d in results if d.get('duplicate')), 2)
        self.assertEqual(s.tool_sets[-1], [])  # final synthesis call offered no tools
        self.assertTrue(any(e['data'].get('type') == 'repeated_tool_calls' for e in r['events'] if e['kind'] == 'recovery'))

    def test_iteration_limit_then_synthesis(self):
        distinct = [call('inspect_page', {'section': 'all'}), call('validate_form'), call('get_page_content', {'max_items': 5}),
                    call('inspect_page', {'section': 'form'}), call('get_page_content', {'max_items': 6}),
                    call('inspect_page', {'section': 'structure'}), call('get_page_content', {'max_items': 7})]
        s = Script(*distinct[:config.MAX_ITERATIONS], text('Summary of C1 and C2.'))
        _, _, r = self.run_agent('assist', s)
        self.assertEqual(r['status'], 'completed')
        self.assertEqual(len(s.seen), config.MAX_ITERATIONS + 1)

    def test_no_final_answer_shows_verified_digest_but_fails(self):
        # one tool result, then empty replies (3 nudged) and an empty final-synthesis reply
        s = Script(call('validate_form'), text(''), text(''), text(''), text(''))
        _, _, r = self.run_agent('assist', s)
        self.assertEqual(r['status'], 'failed')
        self.assertIn('Verified tool findings (not written by the model)', r['answer'])

    def test_ungrounded_element_ids_trigger_rewrite(self):
        s = Script(call('validate_form'), text('Fix C99 now.'), text('C1 and C2 are empty.'))
        _, _, r = self.run_agent('assist', s)
        self.assertEqual(r['answer'], 'C1 and C2 are empty.')
        self.assertTrue(any(e['data'].get('ids') == ['C99'] for e in r['events'] if e['kind'] == 'recovery'))

    def test_text_embedded_tool_call_is_parsed(self):
        s = Script(text('{"name": "validate_form", "arguments": {}}'), text('C1 and C2 are empty.'))
        _, _, r = self.run_agent('assist', s)
        self.assertEqual(r['status'], 'completed')
        self.assertIn('tool_result', kinds(r))

    def test_ids_threads_and_isolation(self):
        t1, r1, run1 = self.run_agent('audit', Script(call('audit_accessibility'), text('Issues: T1, C2.')))
        # all step IDs belong to this run and are sequential
        self.assertTrue(all(e['step_id'].startswith('STEP-' + r1[4:12]) for e in run1['events']))
        self.assertEqual([e['step'] for e in run1['events']], list(range(1, len(run1['events']) + 1)))
        self.assertTrue(all(e['data'].get('run_id', r1) == r1 for e in run1['events']))
        # follow-up: same thread, new run, history (with real tool messages) carried
        follow = Script(call('compare_audits'), text('No change.'))
        t2, r2, run2 = self.run_agent('audit', follow, thread=t1, question='Recheck')
        self.assertEqual(t1, t2)
        self.assertNotEqual(r1, r2)
        roles = [m['role'] for m in follow.seen[0]]
        self.assertIn('tool', roles)
        self.assertTrue(any('Earlier request' in m['content'] for m in follow.seen[0]))
        cmp_result = next(e['data']['result'] for e in run2['events'] if e['kind'] == 'tool_result')
        self.assertFalse(cmp_result['baseline'])  # prior audit from the same thread was used
        # new conversation: new thread, no history
        fresh = Script(call('validate_form'), text('C1 empty.'))
        t3, _, _ = self.run_agent('assist', fresh)
        self.assertNotEqual(t3, t1)
        self.assertEqual([m['role'] for m in fresh.seen[0]], ['system', 'user'])

    def test_concurrent_run_in_same_thread_blocked(self):
        t, _ = store.start(None, 'audit', 'a', 'x')
        with self.assertRaises(ValueError):
            store.start(t, 'audit', 'b', 'x')

    def test_redaction_in_logs(self):
        s = Script(call('validate_form'), text('Contact jane.doe@example.com or 98765 43210 about C1.'))
        _, _, r = self.run_agent('assist', s, question='my email is jane.doe@example.com')
        self.assertNotIn('jane.doe@example.com', str(r))
        self.assertIn('[email]', r['answer'])

    def test_real_snapshot_monitoring_flow(self):
        t, _, _ = self.run_agent('audit', Script(call('audit_accessibility'), text('Baseline has issues on C2.')), page=snapshot('demo_form'))
        s = Script(call('compare_audits'), text('Fewer issues now.'))
        _, _, r = self.run_agent('audit', s, page=snapshot('demo_form_fixed'), thread=t, monitor=True)
        res = next(e['data']['result'] for e in r['events'] if e['kind'] == 'tool_result')
        self.assertTrue(res['changed'])
        self.assertIn('monitoring recheck', s.seen[0][-1]['content'])

    def test_internal_error_never_leaves_run_running(self):
        def boom(messages, schemas):
            raise KeyError('unexpected')
        _, _, r = self.run_agent('assist', Script(boom))
        self.assertEqual(r['status'], 'failed')
        self.assertEqual(r['error'], 'internal_error')


class ParseTests(unittest.TestCase):
    def test_parse_drops_thinking(self):
        p = llm.parse({'message': {'content': ' hi ', 'thinking': 'secret', 'tool_calls': [{'function': {'name': 'x', 'arguments': {}}}]},
                       'eval_count': 3, 'total_duration': 2_000_000})
        self.assertEqual(p['content'], 'hi')
        self.assertNotIn('secret', str(p))
        self.assertEqual(p['usage'], {'eval_count': 3, 'total_duration_ms': 2})
        with self.assertRaises(llm.LLMError):
            llm.parse({'error': 'model not found'})
        self.assertTrue(llm.parse({'message': {'content': 'x'}, 'done_reason': 'length'})['truncated'])


class TruncationTests(StoreTest):
    def test_length_limited_answer_is_flagged(self):
        s = Script(call('validate_form'), {'message': {'content': 'C1 and C2 are'}, 'done_reason': 'length'})
        t, r = store.start(None, 'assist', 'q', PAGE['origin'])
        agent.execute(t, r, 'assist', 'q', PAGE, model='mock', model_call=s)
        self.assertIn('length limit', store.get(r)['answer'])


if __name__ == '__main__':
    unittest.main()
