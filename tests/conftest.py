"""Pytest configuration: isolate every test from the real ./chroma_db.

SW-14 fix: previously tests mutated the shared persistent store. This
conftest redirects both persistent stores (ChromaDB + the SQLite state
store, which lives inside chroma_persist_directory) to a session-scoped
temporary directory.

The patch runs at conftest import time — before any test module is
collected — because the application builds module-level singletons
(``vector_store``, ``state_store``, ``detector``, ``extractor``,
``transcript_ingester``) the moment their modules are imported. Patching
later would leave those singletons pointing at the real store.

The env is also scrubbed at conftest import time: OPENAI_API_KEY is set to
the placeholder (which the LLM components treat as "no key") and the
optional integration tokens are removed, so tests run hermetically no
matter what the developer's .env or shell exports contain. No test makes a
real LLM call.
"""

import atexit
import os
import shutil
import tempfile

# Scrub the environment BEFORE importing config (which loads .env) so a real
# API key or integration token in the developer's env cannot leak into the
# singletons and flip tests into live-LLM mode.
os.environ["OPENAI_API_KEY"] = "your_openai_api_key_here"  # treated as unset
os.environ.pop("OPENAI_BASE_URL", None)
os.environ.pop("SLACK_BOT_TOKEN", None)
os.environ.pop("SLACK_APP_TOKEN", None)
os.environ.pop("GOOGLE_CREDENTIALS_PATH", None)
os.environ.pop("API_KEY", None)

# Point the persistent stores at a temp directory BEFORE test modules import
# application singletons.
_TMP_ROOT = tempfile.mkdtemp(prefix="ika_tests_")

from config import config  # noqa: E402

config.chroma_persist_directory = os.path.join(_TMP_ROOT, "chroma_db")
config.transcript_directory = os.path.join(_TMP_ROOT, "transcripts")

os.makedirs(config.chroma_persist_directory, exist_ok=True)
os.makedirs(config.transcript_directory, exist_ok=True)

# Best-effort cleanup when the interpreter exits.
atexit.register(shutil.rmtree, _TMP_ROOT, ignore_errors=True)
