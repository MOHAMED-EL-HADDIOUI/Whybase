# AGENTS.md

Guidance for AI agents working in this repository. `CLAUDE.md` mirrors this file for Claude Code — keep the two in sync when either changes. Also see `README.md` for the feature overview.

## Project

Whybase (an institutional knowledge agent): ingests decisions from Slack, Google Docs, and meeting transcripts (`./transcripts/` — Zoom/Google Meet exports), extracts structured decisions with an LLM, stores them in ChromaDB, detects contradictions, and answers "why did we do X?" queries. Python backend + FastAPI server + React (Vite) dashboard.

## Commands

```bash
pip install -r requirements.txt          # backend deps
python main.py                           # continuous agent (ingest loop + contradiction loop)
python api_server.py                     # FastAPI backend (binds config.api_host:api_port, default 127.0.0.1:8000)
# or: uvicorn api_server:app --reload

python query_agent.py "Why did we choose PostgreSQL?"   # single CLI query
python query_agent.py                                    # interactive REPL (/stats, /search, /quit)
python query_agent.py --add-samples                      # seed sample decisions

pytest                                   # run tests (repo root)
pytest tests/test_llm_utils.py::TestExtractJson   # single test (class or node id)
```

Frontend (`frontend/`):
```bash
npm install
npm run dev        # vite dev server (frontend expects backend on :8000; no vite proxy — see API base URL below)
npm run build      # tsc -b && vite build
npm run lint       # oxlint (not eslint)
```

Docker: `docker build -t whybase .` builds the dashboard (stage 1) into a backend image that serves it from `./static` alongside `/api/*` (the server has an SPA catch-all). Mount `/app/data` — it holds ChromaDB + the SQLite state store, i.e. the system's memory.

There is no pytest.ini/pyproject.toml — async tests rely on explicit `@pytest.mark.asyncio` markers (strict mode default). Don't remove the markers.

## Configuration

All config is env-driven via `config.py` (pydantic, reads `.env` through python-dotenv). Single global instance: `from config import config`. `.env.example` documents every knob with tuning notes.

- `OPENAI_API_KEY` (+ optional `OPENAI_MODEL`, `OPENAI_BASE_URL` for OpenAI-compatible APIs) — only hard requirement (`config.validate()`); the system degrades without it.
- `SLACK_BOT_TOKEN`/`SLACK_APP_TOKEN`/`SLACK_CHANNELS` enable Slack; `GOOGLE_CREDENTIALS_PATH` (+ `GOOGLE_DOCS_FOLDER_IDS`) enable Google Docs. Guard with `config.is_slack_enabled` / `config.is_google_docs_enabled`.
- Tunable thresholds: `DECISION_CONFIDENCE_THRESHOLD` (0.7), `EXTRACTION_CHUNK_CHARS` (6000), `CONTRADICTION_CONFIDENCE_THRESHOLD` (0.6), `CONTRADICTION_SIMILARITY_PREFILTER` (0.35 — embedding prefilter; 0.0 = full O(n²) LLM sweep), `LLM_TIMEOUT_SECONDS`/`LLM_MAX_RETRIES`/`LLM_CONCURRENCY`.
- API server: `API_KEY` (bearer token; empty = auth disabled and localhost-only bind), `CORS_ORIGINS`, `API_HOST`/`API_PORT`, `RATE_LIMIT_REQUESTS`/`RATE_LIMIT_WINDOW_SECONDS`.
- `VITE_API_URL` / `VITE_API_KEY` (frontend, build-time inlined by Vite; default `http://localhost:8000`) in `frontend/src/api/client.ts`.

## Architecture

**Pipeline** (in `main.py`, class `WhybaseAgent`): ingestors → `DecisionExtractor` (LLM) → `VectorStore` (ChromaDB) → `ContradictionDetector`; `QueryEngine` serves queries. Two async loops run concurrently: ingestion (`ingestion_interval_seconds`, default 300s) and contradiction checks (`contradiction_check_interval_seconds`, 3600s).

**Module singletons** — components are instantiated at import time and shared: `vector_store`, `query_engine`, `detector`, `state_store`. `api_server.py` imports these globals; `main.py` also constructs its own instances in `__init__` — both paths hit the same persistent stores under `config.chroma_persist_directory` (`./chroma_db` by default).

**Durable state** (`storage/state_store.py`, SW-02): thread-safe SQLite `state.db` inside `chroma_persist_directory` with namespaced KV, contradiction persistence, source watermarks/dedup, ingestion status, cumulative token usage, and answer feedback. The old "in-memory only, resets on restart" caveat is gone — `api_server.py` reloads `contradiction_store` and `ingestion_status` from it at startup; `main.py` restores its run counters the same way.

**ChromaDB metadata is flattened to strings**: lists (`tags`, `decision_makers`) are comma-joined on write and re-parsed on read via `VectorStore.hydrate_metadata` — API formatters must go through it rather than comma-splitting inline. New metadata fields need symmetric handling in `VectorStore._build_metadata` and `hydrate_metadata`.

**Embedding selection** (`storage/vector_store.py`): OpenAI `text-embedding-3-small` only when `OPENAI_API_KEY` is set and `OPENAI_BASE_URL` is NOT (`config.uses_openai_embeddings`); any custom base URL or missing key falls back to local `all-MiniLM-L6-v2` sentence-transformers. Cosine space. ⚠️ The active mode is stamped into collection metadata and `_verify_embedding_compatibility` refuses to run over a mismatched collection — switching embedding modes over existing `./chroma_db` data requires deleting the folder to re-embed.

**No-API-key degradation** (by design): vector storage + semantic search work locally; decision extraction, LLM contradiction detection, and synthesized answers require the key (query engine falls back to formatted search results). `GET /api/system` exposes the degraded state.

**LLM layer** (`processing/`): prompts are versioned in `processing/prompts.py` (`get_prompt_version`); shared helpers live in `processing/llm_utils.py` — `extract_json`/`strip_code_fences` (tolerant JSON parsing of free-text LLM responses), `invoke_with_retry` (tenacity), `chunk_text` (chunking long docs, `EXTRACTION_CHUNK_CHARS` with overlap), `redact_pii`. Every LLM call records token usage through `tracking/token_tracker.py` → `state_store` (surfaced at `GET /api/system`). `DecisionExtractor` enforces `decision_confidence_threshold` per extraction and chunks documents; `ContradictionDetector` prefilters candidate pairs by embedding similarity + a persisted pair cache before sending to the LLM, and caps concurrency at `llm_concurrency`. Decision IDs are deterministic hashes of `(source_id, title)` to make re-ingestion idempotent via ChromaDB `upsert`.

**`api_server.py`** is the REST layer (routes under `/api/*` + `/health`), with optional bearer auth (`API_KEY`; destructive routes always require it when configured), CORS from `CORS_ORIGINS`, and simple in-memory per-IP rate limiting. Long-running syncs/contradiction checks run via FastAPI `BackgroundTasks` and report through `GET /api/ingestion/status`. It also serves the built dashboard (`frontend/dist` → `static/`) with an SPA fallback when present.

**Frontend**: React 19 + react-router v7 + Tailwind v4 + lucide-react + recharts. Routes/pages defined in `src/App.tsx` (Dashboard, AskKnowledge, Decisions, DecisionDetail, Timeline, Contradictions, Sources, Ingestion); all backend calls go through typed wrappers in `src/api/client.ts` (types in `src/types/index.ts`), which sends `VITE_API_KEY` as a bearer token when set.

## Testing

`tests/conftest.py` redirects **both** persistent stores (ChromaDB and the SQLite state store) to a session-scoped temp dir at import time — before test modules import the app singletons — so tests no longer mutate `./chroma_db`. This is load-bearing: patching later would leave the module-level singletons pointing at the real stores. It also scrubs `OPENAI_API_KEY` (to the placeholder) and optional integration tokens so the suite runs hermetically.

Suite: `test_agent.py` (models/config/vector store), `test_api_server.py`, `test_contradiction_detector.py`, `test_decision_extractor.py`, `test_llm_utils.py`, `test_transcript_ingestor.py`.
