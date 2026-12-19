"""Execution-log exports shared by the API, dashboard and CLI (JSON is the run dict itself)."""
import csv
import io
import json


def run_events_csv(run):
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(['thread_id', 'run_id', 'step_id', 'step', 'timestamp', 'event', 'duration_ms', 'data'])
    for e in run['events']:
        w.writerow([run['thread_id'], run['run_id'], e['step_id'], e['step'], e['time'], e['kind'], e.get('duration_ms') or '',
                    json.dumps(e['data'], ensure_ascii=False)])
    return out.getvalue()


def _block(value, limit=4000):
    text = value if isinstance(value, str) else json.dumps(value, indent=2, ensure_ascii=False)
    if len(text) > limit:
        text = text[:limit] + '\n… [truncated in this view; full data is in the JSON export]'
    return '```\n' + text + '\n```'


def run_markdown(run, full_messages=False):
    """Readable transcript: query -> LLM response -> tool call -> tool result -> ... -> final answer."""
    lines = [f"# AccessBridge run {run['run_id']}", '',
             f"- **Thread ID:** `{run['thread_id']}`", f"- **Run ID:** `{run['run_id']}`",
             f"- **Mode:** {run['mode']}  ·  **Model:** {run.get('model')}  ·  **Language:** {run.get('language')}",
             f"- **Status:** {run['status']}  ·  **Created:** {run.get('created')}  ·  **Duration:** "
             f"{(run.get('duration_ms') or 0) / 1000:.1f}s",
             f"- **LLM calls:** {run.get('llm_calls')}  ·  **Tool results:** {run.get('tool_calls')}",
             f"- **Origin:** {run.get('origin')}", '', f"**User request:** {run.get('question')}", '']
    for e in run['events']:
        d, k = e['data'], e['kind']
        head = f"### {e['step_id']} · {k}" + (f" · {e['duration_ms']} ms" if e.get('duration_ms') else '')
        if k == 'llm_call':
            lines += [head, f"LLM call #{d['llm_call']} ({d['phase']}), {d['message_count']} messages sent, "
                            f"tools offered: {', '.join(d['tools_offered']) or 'none'}"]
            msgs = d.get('messages', [])
            shown = msgs if full_messages else msgs[-2:]
            if not full_messages and len(msgs) > 2:
                lines.append(f"<details><summary>Full input conversation ({len(msgs)} messages)</summary>\n\n" +
                             _block(msgs, 20000) + '\n\n</details>')
            else:
                lines.append(_block(shown))
        elif k == 'llm_response':
            calls = ', '.join(f"{c['name']}({json.dumps(c['arguments'], ensure_ascii=False)})" for c in d['tool_calls'])
            lines += [head, f"Usage: {d.get('usage')}", f"**Tool calls requested:** {calls}" if calls else '**Text response:**']
            if d.get('content'):
                lines.append(_block(d['content']))
        elif k == 'tool_call':
            lines += [head, f"Tool `{d['tool']}` · original args `{json.dumps(d.get('original_arguments'), ensure_ascii=False)}`"
                            f" → normalized `{json.dumps(d.get('normalized_arguments'), ensure_ascii=False)}`"]
            if d.get('normalization_warnings'):
                lines.append('Warnings: ' + '; '.join(d['normalization_warnings']))
            if d.get('rejected'):
                lines.append(f"Rejected: {d.get('reason')}")
        elif k == 'tool_result':
            lines += [head, f"Result of `{d['tool']}`:", _block(d['result'], 2500)]
        elif k == 'final_answer':
            lines += [head, _block(d['answer']), f"Grounding: {d.get('grounding')}"]
        else:
            lines += [head, _block(d, 1500)]
        lines.append('')
    lines += ['## Final response', '', run.get('answer') or '(none)', '']
    return '\n'.join(lines)
