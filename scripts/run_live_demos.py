"""Run the demonstration scenarios with the LIVE local model and export genuine execution logs.

Each scenario runs the real agent on a page snapshot captured by the extension's own scanner
(demo/snapshots/*.json, refresh with scripts/capture_snapshot.py). Runs are stored in the normal
execution store, so they also appear in the side panel History tab, the dashboard and the CLI.

Usage: python scripts/run_live_demos.py [--model qwen2.5:1.5b] [--only demo_audit,w3c_before]
Outputs: docs/logs/<scenario>.md (readable transcript) and .json (complete run with every step).
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from backend import agent, config, store  # noqa: E402
from backend.exports import run_markdown  # noqa: E402

LOGS = ROOT / 'docs' / 'logs'

# (name, snapshot, mode, question, language, follow_up_of)
SCENARIOS = [
    ('01_demo_form_assist', 'demo_form', 'assist', 'What do I need to fill in on https://example.com/form? Explain simply.', 'English', None),
    ('02_demo_form_audit', 'demo_form', 'audit', 'Audit this page for accessibility barriers and give fixes.', 'English', None),
    ('03_demo_form_fixed_compare', 'demo_form_fixed', 'audit', 'I fixed the form. Compare with the previous audit: what changed?', 'English', '02_demo_form_audit'),
    ('04_w3c_bad_before_audit', 'w3c_bad_before', 'audit', 'Audit this page for accessibility problems.', 'English', None),
    ('05_w3c_bad_after_compare', 'w3c_bad_after', 'audit', 'This is the repaired version of the site. Compare with the previous audit.', 'English', '04_w3c_bad_before_audit'),
    ('06_education_assist_hindi', 'education_photosynthesis', 'assist', 'Explain what this page is about in simple words for a school student.', 'Hindi', None),
    ('07_docs_audit', 'docs_python_tutorial', 'audit', 'Check this documentation page for accessibility issues.', 'English', None),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', default=config.DEFAULT_MODEL)
    ap.add_argument('--only', help='comma-separated scenario names')
    a = ap.parse_args()
    LOGS.mkdir(parents=True, exist_ok=True)
    store.init()
    threads, summary = {}, []
    only = set(a.only.split(',')) if a.only else None
    for name, snap, mode, question, language, parent in SCENARIOS:
        if only and name not in only:
            continue
        page = json.loads((ROOT / 'demo' / 'snapshots' / f'{snap}.json').read_text(encoding='utf-8'))
        thread = threads.get(parent)
        t0 = time.time()
        t, r = store.start(thread, mode, question, page['origin'], model=a.model, language=language)
        threads[name] = t
        print(f'> {name}: {mode} on {snap} ({language}) …', flush=True)
        agent.execute(t, r, mode, question, page, language=language, model=a.model)
        run = store.get(r)
        (LOGS / f'{name}.md').write_text(run_markdown(run), encoding='utf-8')
        (LOGS / f'{name}.json').write_text(json.dumps(run, indent=2, ensure_ascii=False), encoding='utf-8')
        tools_used = [e['data']['tool'] for e in run['events'] if e['kind'] == 'tool_result']
        recov = [e['data'].get('type') for e in run['events'] if e['kind'] == 'recovery']
        warn = sum(1 for e in run['events'] if e['kind'] == 'tool_call' and e['data'].get('normalization_warnings'))
        row = {'scenario': name, 'status': run['status'], 'thread_id': t, 'run_id': r, 'seconds': round(time.time() - t0),
               'llm_calls': run['llm_calls'], 'tools': tools_used, 'normalized_calls': warn, 'recoveries': recov}
        summary.append(row)
        print(f'  {run["status"]} in {row["seconds"]}s · LLM calls {run["llm_calls"]} · tools {tools_used} · recoveries {recov}', flush=True)
    # Rebuild the summary from every saved scenario log (so running one scenario keeps the others' rows).
    summary = []
    for name, *_ in SCENARIOS:
        f = LOGS / f'{name}.json'
        if not f.exists():
            continue
        run = json.loads(f.read_text(encoding='utf-8'))
        summary.append({'scenario': name, 'status': run['status'], 'thread_id': run['thread_id'], 'run_id': run['run_id'],
                        'seconds': round((run.get('duration_ms') or 0) / 1000), 'llm_calls': run['llm_calls'],
                        'tools': [e['data']['tool'] for e in run['events'] if e['kind'] == 'tool_result'],
                        'normalized_calls': sum(1 for e in run['events'] if e['kind'] == 'tool_call' and e['data'].get('normalization_warnings')),
                        'recoveries': [e['data'].get('type') for e in run['events'] if e['kind'] == 'recovery']})
    (LOGS / 'summary.json').write_text(json.dumps({'model': a.model, 'runs': summary}, indent=2), encoding='utf-8')
    lines = ['| Scenario | Status | LLM calls | Tools chosen by the model | Normalized calls | Recoveries | Time |', '|---|---|---|---|---|---|---|']
    lines += [f"| [{s['scenario']}]({s['scenario']}.md) | {s['status']} | {s['llm_calls']} | {', '.join(s['tools'])} | {s['normalized_calls']} | {', '.join(x for x in s['recoveries'] if x) or '—'} | {s['seconds']}s |" for s in summary]
    (LOGS / 'SUMMARY.md').write_text(f'# Live execution logs ({a.model})\n\nGenerated by `scripts/run_live_demos.py` with a real local Ollama model. '
                                     'Each link is the full transcript: every LLM input/output, tool call (original and normalized arguments), tool result and the final answer.\n\n'
                                     + '\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
