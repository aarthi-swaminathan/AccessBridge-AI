"""Thin Ollama client. Returns a normalized response so the agent never depends on provider quirks."""
import json, time, urllib.request, urllib.error, socket
from functools import lru_cache
from . import config

class LLMError(RuntimeError):
    """Model call failed (bad response, model missing, Ollama error)."""

class LLMTimeout(LLMError):
    """Model call exceeded the configured timeout or Ollama was unreachable."""

def _post(path, payload, timeout):
    req = urllib.request.Request(config.OLLAMA_URL + path, json.dumps(payload).encode(), {'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except (socket.timeout, TimeoutError) as e:
        raise LLMTimeout(f'Model call exceeded {timeout}s') from e
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors='replace')[:300]
        raise LLMError(f'Ollama returned HTTP {e.code}: {body}') from e
    except urllib.error.URLError as e:
        if isinstance(e.reason, (socket.timeout, TimeoutError)):
            raise LLMTimeout(f'Model call exceeded {timeout}s') from e
        raise LLMTimeout(f'Ollama is not reachable at {config.OLLAMA_URL}: {e.reason}') from e

def list_models():
    """Installed Ollama models with their capabilities."""
    req = urllib.request.Request(config.OLLAMA_URL + '/api/tags')
    with urllib.request.urlopen(req, timeout=5) as r:
        data = json.load(r)
    out = []
    for m in data.get('models', []):
        caps = m.get('capabilities') or capabilities(m['name'])
        out.append({'name': m['name'], 'size_gb': round(m.get('size', 0) / 1e9, 2),
                    'parameters': m.get('details', {}).get('parameter_size', ''), 'tools': 'tools' in caps,
                    'thinking': 'thinking' in caps})
    return out

@lru_cache(maxsize=32)
def capabilities(model):
    try:
        return tuple(_post('/api/show', {'model': model}, 10).get('capabilities', []))
    except LLMError:
        return ()

def warm(model):
    """Load the model into memory ahead of the first request (avoids a cold start on the first run)."""
    try:
        _post('/api/generate', {'model': model, 'keep_alive': config.KEEP_ALIVE}, config.LLM_TIMEOUT_S)
        return True
    except LLMError:
        return False


def chat(model, messages, tools):
    """Call Ollama /api/chat. Sends `think: false` only to models that support thinking
    (sending it to other models is rejected by some Ollama versions)."""
    payload = {'model': model, 'messages': messages, 'stream': False, 'keep_alive': config.KEEP_ALIVE,
               'options': {'temperature': 0, 'num_ctx': config.NUM_CTX, 'num_predict': config.NUM_PREDICT,
                           'repeat_penalty': 1.1}}
    if tools:
        payload['tools'] = tools
    if 'thinking' in capabilities(model):
        payload['think'] = False
    return _post('/api/chat', payload, config.LLM_TIMEOUT_S)

def parse(raw):
    """Normalize an Ollama response into content, tool calls and usage. Provider thinking is dropped."""
    if not isinstance(raw, dict) or not isinstance(raw.get('message'), dict):
        raise LLMError('Model response had no message object.')
    m = raw['message']
    calls = []
    for c in m.get('tool_calls') or []:
        f = (c or {}).get('function') or {}
        calls.append({'name': f.get('name') or '', 'arguments': f.get('arguments')})
    usage = {k: raw[k] for k in ('prompt_eval_count', 'eval_count') if k in raw}
    if 'total_duration' in raw:
        usage['total_duration_ms'] = round(raw['total_duration'] / 1e6)
    return {'content': (m.get('content') or '').strip(), 'tool_calls': calls, 'usage': usage,
            'truncated': raw.get('done_reason') == 'length'}
