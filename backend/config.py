"""Runtime configuration. Every value can be overridden with an environment variable."""
import os

def _int(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default

DEFAULT_MODEL = os.environ.get('ACCESSBRIDGE_MODEL', 'qwen2.5:1.5b')
OLLAMA_URL = os.environ.get('OLLAMA_URL', 'http://127.0.0.1:11434').rstrip('/')
LLM_TIMEOUT_S = _int('ACCESSBRIDGE_LLM_TIMEOUT', 180)      # one model call
RUN_DEADLINE_S = _int('ACCESSBRIDGE_RUN_DEADLINE', 900)    # whole run
MAX_ITERATIONS = _int('ACCESSBRIDGE_MAX_ITERATIONS', 6)    # tool-calling LLM turns
MAX_TOOL_CALLS_PER_TURN = 4
LLM_RETRIES = 1                                            # extra attempts after timeout/connection error
NUM_CTX = _int('ACCESSBRIDGE_NUM_CTX', 8192)               # context window requested from Ollama
NUM_PREDICT = _int('ACCESSBRIDGE_NUM_PREDICT', 450)        # max output tokens per call (prevents runaway generation)
TOOL_RESULT_CHARS = _int('ACCESSBRIDGE_TOOL_RESULT_CHARS', 2500)   # model-visible size of one tool result
HISTORY_RESULT_CHARS = 900                                 # model-visible size of a tool result from an earlier run
MAX_CONTEXT_CHARS = 60000                                  # hard cap on a run's conversation
KEEP_ALIVE = os.environ.get('ACCESSBRIDGE_KEEP_ALIVE', '30m')   # keep the model loaded between runs
PORT = _int('ACCESSBRIDGE_PORT', 8765)
