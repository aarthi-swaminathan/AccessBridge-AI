"""Tool schemas, normalization and deterministic function accuracy."""
import unittest

from backend import tools
from backend.tools import ToolContext, ToolError, registry
from backend.tools.report_generator import run_report, to_csv, to_html
from tests.helpers import PAGE, snapshot


class SchemaTests(unittest.TestCase):
    def test_every_tool_has_name_description_schema(self):
        self.assertGreaterEqual(len(tools.REGISTRY), 6)
        groups = {t.group for t in tools.REGISTRY.values()}
        self.assertEqual(groups, {'Page Inspector', 'Accessibility Auditor', 'Form Validator', 'Content Adapter',
                                  'Report Generator', 'Change Monitor'})
        for t in tools.REGISTRY.values():
            s = t.schema()['function']
            self.assertRegex(s['name'], r'^[a-z_]+$')
            self.assertGreater(len(s['description']), 40)
            self.assertEqual(s['parameters']['type'], 'object')
            self.assertFalse(s['parameters']['additionalProperties'])
            for prop in s['parameters']['properties'].values():
                self.assertIn('type', prop)
                self.assertIn('description', prop)

    def test_mode_tool_sets(self):
        assist = {s['function']['name'] for s in tools.schemas('assist')}
        audit = {s['function']['name'] for s in tools.schemas('audit')}
        self.assertEqual(assist, {'inspect_page', 'validate_form', 'get_page_content'})
        self.assertIn('audit_accessibility', audit)
        self.assertNotIn('compare_audits', assist)


class NormalizationTests(unittest.TestCase):
    def ctx(self):
        return ToolContext(page=PAGE)

    def test_hallucinated_url_is_dropped_not_fetched(self):
        name, args, warnings, result = tools.dispatch('inspect_page', {'page': 'https://example.com/form'}, self.ctx(), 'audit')
        self.assertEqual(args, {})
        self.assertEqual(result['status'], 'ok')
        self.assertIn('never opens URLs', warnings[0])
        self.assertEqual(result['origin'], 'https://example.org')  # snapshot origin, not the hallucinated URL

    def test_string_json_args_and_enum_case(self):
        _, args, _, _ = tools.dispatch('inspect_page', '{"section": "FORM"}', self.ctx(), 'audit')
        self.assertEqual(args, {'section': 'form'})

    def test_array_from_comma_string_and_int_clamp(self):
        _, args, _, r = tools.dispatch('audit_accessibility', {'checks': 'Contrast, labels'}, self.ctx(), 'audit')
        self.assertEqual(args['checks'], ['contrast', 'labels'])
        self.assertEqual(set(r['issues_by_category']), {'contrast', 'label'})
        _, args, _, _ = tools.dispatch('get_page_content', {'max_items': '500'}, self.ctx(), 'assist')
        self.assertEqual(args['max_items'], 60)

    def test_name_normalization_and_errors(self):
        self.assertEqual(registry.normalize_name('functions.Inspect-Page', 'audit'), 'inspect_page')
        with self.assertRaises(ToolError) as e:
            tools.dispatch('browse_web', {}, self.ctx(), 'audit')
        self.assertEqual(e.exception.code, 'unknown_tool')
        self.assertIn('inspect_page', e.exception.hint)
        with self.assertRaises(ToolError) as e:
            tools.dispatch('compare_audits', {}, self.ctx(), 'assist')
        self.assertEqual(e.exception.code, 'tool_not_in_mode')
        with self.assertRaises(ToolError) as e:
            tools.dispatch('inspect_page', {'section': 'everything'}, self.ctx(), 'audit')
        self.assertIn("['all', 'form', 'structure']", e.exception.message)
        self.assertEqual(e.exception.as_result()['status'], 'error')

    def test_tool_crash_becomes_structured_error(self):
        with self.assertRaises(ToolError) as e:
            tools.dispatch('inspect_page', {}, ToolContext(page={'controls': 'not-a-list'}), 'audit')
        self.assertEqual(e.exception.code, 'tool_failed')


class DeterministicTests(unittest.TestCase):
    def test_contrast_math(self):
        self.assertEqual(tools.contrast('rgb(0, 0, 0)', 'rgb(255, 255, 255)'), 21)
        self.assertAlmostEqual(tools.contrast('rgb(170, 170, 170)', 'rgb(255, 255, 255)'), 2.32, places=2)
        self.assertAlmostEqual(tools.contrast('rgb(118, 118, 118)', 'rgb(255, 255, 255)'), 4.54, places=2)
        self.assertIsNone(tools.contrast('rgba(0, 0, 0, 0.5)', 'rgb(255, 255, 255)'))

    def test_audit_findings(self):
        r = tools.run_audit(PAGE)
        cats = r['issues_by_category']
        self.assertEqual(cats, {'label': 1, 'keyboard': 1, 'alt_text': 1, 'contrast': 1, 'heading': 1})
        self.assertIn('2.32:1', next(i for i in r['issues'] if i['category'] == 'contrast')['detail'])

    def test_form_validation(self):
        r = tools.dispatch('validate_form', {}, ToolContext(page=PAGE), 'assist')[3]
        self.assertEqual([x['id'] for x in r['required_but_empty']], ['C1', 'C2'])
        self.assertEqual(r['unlabelled_fields'], ['C2'])
        self.assertFalse(r['ready_to_submit'])

    def test_type_mismatch_and_document_requirements(self):
        page = {'controls': [{'id': 'C1', 'tag': 'input', 'type': 'text', 'label': 'Email address'},
                             {'id': 'C2', 'tag': 'input', 'type': 'file', 'label': 'ID proof', 'upload': '.pdf', 'required': True}]}
        r = tools.dispatch('validate_form', {}, ToolContext(page=page), 'assist')[3]
        self.assertEqual(r['type_mismatches'][0]['suggested_type'], 'email')
        self.assertEqual(r['document_requirements'][0]['accepted_types'], '.pdf')

    def test_prompt_injection_flagged(self):
        r = tools.dispatch('get_page_content', {}, ToolContext(page=PAGE), 'assist')[3]
        self.assertEqual(r['flagged_as_possible_prompt_injection'][0]['id'], 'T2')
        self.assertFalse(any('Ignore previous' in t for t in r['visible_text']))

    def test_compare_and_report(self):
        before, after = snapshot('demo_form'), snapshot('demo_form_fixed')
        prior = tools.run_audit(before)
        r = tools.dispatch('compare_audits', {}, ToolContext(page=after, prior_audit=prior), 'audit')[3]
        self.assertFalse(r['baseline'])
        self.assertLess(r['current_issue_count'], r['previous_issue_count'])
        ctx = ToolContext(page=before, results=[('audit_accessibility', {'status': 'ok', **prior})])
        rep = tools.dispatch('consolidate_report', {}, ctx, 'audit')[3]
        self.assertEqual(rep['total_issues'], prior['issue_count'])
        with self.assertRaises(ToolError):
            tools.dispatch('consolidate_report', {}, ToolContext(page=before), 'audit')

    def test_real_snapshots(self):
        bad, good = tools.run_audit(snapshot('w3c_bad_before')), tools.run_audit(snapshot('w3c_bad_after'))
        self.assertGreater(bad['issue_count'], good['issue_count'])
        self.assertGreater(bad['issues_by_category'].get('alt_text', 0), 0)
        for name in ('education_photosynthesis', 'docs_python_tutorial'):
            self.assertIn('issues', tools.run_audit(snapshot(name)))

    def test_exports(self):
        run = {'run_id': 'RUN-x', 'thread_id': 'TH-x', 'mode': 'audit', 'status': 'completed', 'answer': 'A <b>',
               'events': [{'kind': 'tool_result', 'data': {'tool': 'audit_accessibility', 'result': {'status': 'ok', **tools.run_audit(PAGE)}}}]}
        rep = run_report(run)
        self.assertEqual(len(rep['issues']), 5)
        self.assertEqual(len(to_csv(rep).strip().splitlines()), 6)
        self.assertIn('A &lt;b&gt;', to_html(rep))


if __name__ == '__main__':
    unittest.main()
