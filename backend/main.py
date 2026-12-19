"""Local FastAPI backend. All data endpoints require the local token (X-AccessBridge-Token)."""
import json
import os
import secrets
import threading
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel, Field

from . import agent, config, llm, store
from .exports import run_markdown, run_events_csv
from .tools import report_generator

ROOT = Path(__file__).resolve().parent.parent
store.init()
store.recover()

TOKEN_FILE = store.DB.parent / 'token'
if not TOKEN_FILE.exists():
    fd = os.open(TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as f:
        f.write(secrets.token_urlsafe(24))
TOKEN = TOKEN_FILE.read_text().strip()
if os.environ.get('ACCESSBRIDGE_PRINT_TOKEN', '1') == '1':
    print(f'AccessBridge local token: {TOKEN}  (also stored in {TOKEN_FILE}; do not share it)', flush=True)

app = FastAPI(title='AccessBridge AI', version='1.0.0')
if os.environ.get('ACCESSBRIDGE_WARM', '1') == '1':
    threading.Thread(target=llm.warm, args=(config.DEFAULT_MODEL,), daemon=True).start()
app.add_middleware(CORSMiddleware, allow_origin_regex=r'chrome-extension://[a-p]{32}',
                   allow_methods=['GET', 'POST'], allow_headers=['Content-Type', 'X-AccessBridge-Token'])


def auth(x_accessbridge_token: str = Header(default='')):
    if not secrets.compare_digest(x_accessbridge_token.encode(), TOKEN.encode()):
        raise HTTPException(401, 'Invalid local token. Copy it from the backend terminal or the token file.')


class Start(BaseModel):
    thread_id: str | None = Field(default=None, max_length=80)
    mode: Literal['assist', 'audit']
    question: str = Field(min_length=1, max_length=3000)
    language: str = Field(default='English', max_length=40)
    model: str | None = Field(default=None, max_length=80)
    page: dict
    monitor: bool = False


def _need_run(run_id):
    r = store.get(run_id)
    if not r:
        raise HTTPException(404, 'Unknown run ID.')
    return r


@app.get('/ping')
def ping():
    """Unauthenticated liveness check (reveals nothing)."""
    return {'ok': True}


@app.get('/health', dependencies=[Depends(auth)])
def health():
    try:
        models = llm.list_models()
        ollama = 'ok'
    except Exception as e:
        models, ollama = [], f'unreachable: {e}'
    return {'status': 'ok', 'default_model': config.DEFAULT_MODEL, 'provider': 'local Ollama', 'ollama': ollama,
            'models': [m for m in models if m['tools']], 'max_iterations': config.MAX_ITERATIONS}


@app.get('/models', dependencies=[Depends(auth)])
def models():
    try:
        return [m for m in llm.list_models() if m['tools']]
    except Exception as e:
        raise HTTPException(503, f'Ollama is not reachable: {e}')


@app.get('/tools', dependencies=[Depends(auth)])
def tool_catalog():
    from .tools import REGISTRY
    return [{'name': t.name, 'group': t.group, 'modes': t.modes, 'description': t.description,
             'parameters': t.schema()['function']['parameters']} for t in REGISTRY.values()]


@app.post('/runs', dependencies=[Depends(auth)])
def start_run(data: Start):
    if len(json.dumps(data.page)) > 250000:
        raise HTTPException(413, 'Page snapshot too large.')
    if data.thread_id and not store.thread_exists(data.thread_id):
        raise HTTPException(404, 'Unknown thread; start a new conversation.')
    model = data.model or config.DEFAULT_MODEL
    try:
        thread, run = store.start(data.thread_id, data.mode, data.question, data.page.get('origin', ''),
                                  model=model, language=data.language, monitor=data.monitor)
    except ValueError as e:
        raise HTTPException(409, str(e))
    threading.Thread(target=agent.execute, daemon=True,
                     args=(thread, run, data.mode, data.question, data.page, data.language, data.monitor, model)).start()
    return {'thread_id': thread, 'run_id': run, 'model': model}


@app.get('/runs', dependencies=[Depends(auth)])
def list_runs(status: str | None = None, q: str | None = None, limit: int = Query(50, le=500)):
    return store.runs(status=status, limit=limit, query=q)


@app.get('/runs/{run_id}', dependencies=[Depends(auth)])
def get_run(run_id: str, after: int = 0):
    r = store.get(run_id, after=after)
    if not r:
        raise HTTPException(404, 'Unknown run ID.')
    return r


@app.get('/runs/{run_id}/report', dependencies=[Depends(auth)])
def report(run_id: str, format: Literal['json', 'csv', 'html', 'md', 'events_csv'] = 'json'):
    r = _need_run(run_id)
    rep = report_generator.run_report(r)
    if format == 'csv':
        return PlainTextResponse(report_generator.to_csv(rep), media_type='text/csv')
    if format == 'html':
        return HTMLResponse(report_generator.to_html(rep))
    if format == 'md':
        return PlainTextResponse(run_markdown(r), media_type='text/markdown')
    if format == 'events_csv':
        return PlainTextResponse(run_events_csv(r), media_type='text/csv')
    return rep


@app.get('/runs/{run_id}/csv', dependencies=[Depends(auth)])
def export_csv(run_id: str):
    return PlainTextResponse(run_events_csv(_need_run(run_id)), media_type='text/csv')


@app.get('/threads', dependencies=[Depends(auth)])
def threads(q: str | None = None):
    return store.threads(query=q)


@app.get('/threads/{thread_id}', dependencies=[Depends(auth)])
def thread(thread_id: str):
    return store.thread_runs(thread_id)


@app.get('/stats', dependencies=[Depends(auth)])
def stats():
    return store.stats()


@app.get('/', response_class=HTMLResponse)
def dashboard():
    return (Path(__file__).parent / 'dashboard.html').read_text(encoding='utf-8')


@app.get('/demo', response_class=HTMLResponse)
def demo():
    return (ROOT / 'demo' / 'sample.html').read_text(encoding='utf-8')


@app.get('/demo/fixed', response_class=HTMLResponse)
def demo_fixed():
    return (ROOT / 'demo' / 'sample_fixed.html').read_text(encoding='utf-8')
