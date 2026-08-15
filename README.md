# Institutional Knowledge Agent

An AI agent that continuously listens to meetings/Slack/docs, builds a structured, queryable "why did we do X" knowledge base, and proactively flags when a new decision contradicts an old one.

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    Institutional Knowledge Agent                 │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐          │
│  │   Slack      │  │   Google     │  │   Zoom/      │          │
│  │   Ingestion  │  │   Docs       │  │   Meet       │          │
│  │   Module     │  │   Ingestion  │  │   Transcripts│          │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘          │
│         │                 │                 │                   │
│         └─────────────────┴─────────────────┘                   │
│                           │                                     │
│                  ┌────────▼────────┐                            │
│                  │  Document       │                            │
│                  │  Processor      │                            │
│                  └────────┬────────┘                            │
│                           │                                     │
│                  ┌────────▼────────┐                            │
│                  │  Decision       │                            │
│                  │  Extractor      │                            │
│                  │  (LLM-powered)  │                            │
│                  └────────┬────────┘                            │
│                           │                                     │
│         ┌─────────────────┴─────────────────┐                  │
│         │                                   │                   │
│  ┌──────▼───────┐                  ┌───────▼───────┐           │
│  │  ChromaDB    │                  │  Decision     │           │
│  │  Vector DB   │                  │  Graph        │           │
│  │  (Semantic)  │                  │  (Relations)  │           │
│  └──────┬───────┘                  └───────┬───────┘           │
│         │                                   │                   │
│         └─────────────────┬─────────────────┘                   │
│                           │                                     │
│                  ┌────────▼────────┐                            │
│                  │  Contradiction  │                            │
│                  │  Detector       │                            │
│                  │  (Continuous)   │                            │
│                  └────────┬────────┘                            │
│                           │                                     │
│                  ┌────────▼────────┐                            │
│                  │  Query Engine   │                            │
│                  │  & API          │                            │
│                  └─────────────────┘                            │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

## Features

- **Continuous Ingestion**: Listens to Slack, Google Docs, and meeting transcripts
- **Decision Extraction**: Uses LLM to extract decisions, rationale, and context
- **Semantic Search**: Vector database for finding related decisions
- **Contradiction Detection**: Proactively flags conflicting decisions
- **Query Interface**: Natural language queries about past decisions
- **Knowledge Graph**: Tracks relationships between decisions

## Quick Start

1. Set up environment variables in `.env`:
   ```
   OPENAI_API_KEY=your_key_here
   SLACK_BOT_TOKEN=xoxb-...
   SLACK_APP_TOKEN=xapp-...
   ```

2. Run the agent:
   ```bash
   python main.py
   ```

3. Query the knowledge base:
   ```bash
   python query_agent.py "Why did we choose AWS over GCP?"
   ```

## Project Structure

```
institutional-knowledge-agent/
├── main.py                 # Main entry point
├── config.py              # Configuration management
├── models/
│   ├── decision.py        # Decision data models
│   └── document.py        # Document data models
├── ingestors/
│   ├── slack_ingestor.py  # Slack message ingestion
│   ├── docs_ingestor.py   # Google Docs ingestion
│   └── transcript_ingestor.py  # Meeting transcript ingestion
├── processors/
│   ├── document_processor.py  # Document preprocessing
│   └── decision_extractor.py  # LLM-based decision extraction
├── storage/
│   ├── vector_store.py    # ChromaDB vector storage
│   └── knowledge_graph.py # Decision relationship graph
├── detector/
│   └── contradiction_detector.py  # Detects conflicting decisions
├── api/
│   └── query_engine.py    # Query interface
└── tests/
    └── test_agent.py      # Test suite
```

## License

MIT
