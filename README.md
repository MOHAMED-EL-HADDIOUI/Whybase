<p align="center">
  <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 500 160" role="img" aria-label="Whybase — why your decisions were made">
  <defs>
    <linearGradient id="wb-bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#4F46E5"/>
      <stop offset="1" stop-color="#9333EA"/>
    </linearGradient>
  </defs>
  <!-- Icon: a question mark drawn as a connected decision graph -->
  <rect x="16" y="16" width="128" height="128" rx="30" fill="url(#wb-bg)"/>
  <path d="M 60 64 C 60 38 100 38 100 64 C 100 77 81 76 80 90" fill="none" stroke="#ffffff" stroke-width="10" stroke-linecap="round"/>
  <circle cx="60" cy="64" r="8" fill="#ffffff"/>
  <circle cx="80" cy="90" r="8" fill="#ffffff"/>
  <circle cx="80" cy="114" r="9" fill="#ffffff"/>
  <!-- Wordmark + tagline (light theme) -->
  <text x="172" y="88" font-family="'Segoe UI', system-ui, -apple-system, sans-serif" font-size="58" font-weight="700" letter-spacing="-1" fill="#0F172A">Whybase</text>
  <text x="175" y="125" font-family="'Segoe UI', system-ui, -apple-system, sans-serif" font-size="21" fill="#64748B">Why your decisions were made</text>
</svg>

<img width="300" height="96" alt="logo" src="https://github.com/user-attachments/assets/6d532896-e5da-4e76-b338-03974cbd70e0" />

</p>

# Whybase

An AI agent that continuously listens to meetings/Slack/docs, builds a structured, queryable "why did we do X" knowledge base, and proactively flags when a new decision contradicts an old one.

## The Problem

When employees leave, companies lose undocumented decisions and context — this quietly costs enterprises huge onboarding time and repeated mistakes. This agent solves that by:

1. **Continuous Ingestion**: Automatically capturing decisions from Slack, Google Docs, and meeting transcripts
2. **Decision Extraction**: Using LLMs to identify and structure decisions with their rationale and context
3. **Semantic Search**: Vector database for finding related decisions even with different wording
4. **Contradiction Detection**: Proactively flagging conflicting decisions before they cause problems
5. **Natural Language Queries**: Ask "Why did we choose AWS over GCP?" and get comprehensive answers

## Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure Environment

Create a `.env` file with your API keys:

```bash
# Required for LLM features
OPENAI_API_KEY=your_openai_api_key_here

# Optional: Slack integration
SLACK_BOT_TOKEN=xoxb-...
SLACK_APP_TOKEN=xapp-...
SLACK_CHANNELS=general,random,engineering

# Optional: Google Docs integration
GOOGLE_CREDENTIALS_PATH=/path/to/service_account.json
GOOGLE_DOCS_FOLDER_IDS=folder_id_1,folder_id_2
```

### 3. Run the Agent

```bash
# Start the continuous agent (ingests and monitors)
python main.py
```

### 4. Query the Knowledge Base

```bash
# Interactive mode
python query_agent.py

# Single query
python query_agent.py "Why did we choose PostgreSQL over MongoDB?"

# Add sample data for testing
python query_agent.py --add-samples

# View stats
python query_agent.py /stats
```

## Project Structure

```
whybase/
├── main.py                      # Main entry point (continuous agent)
├── config.py                    # Configuration management
├── query_agent.py               # Interactive query CLI
├── models/
│   └── decision.py              # Decision, Contradiction, Document models
├── ingestors/
│   ├── slack_ingestor.py        # Slack message ingestion
│   ├── docs_ingestor.py         # Google Docs ingestion
│   └── transcript_ingestor.py   # Meeting transcript ingestion
├── processors/
│   └── decision_extractor.py    # LLM-based decision extraction
├── storage/
│   └── vector_store.py          # ChromaDB vector storage
├── detector/
│   └── contradiction_detector.py # Detects conflicting decisions
├── api/
│   └── query_engine.py          # Natural language query interface
└── tests/
    └── test_agent.py            # Test suite
```

## Key Features

### 1. Multi-Source Ingestion

- **Slack**: Captures messages from configured channels in real-time or batch mode
- **Google Docs**: Reads documents from specified Drive folders
- **Meeting Transcripts**: Parses Zoom and Google Meet transcript exports

### 2. Intelligent Decision Extraction

The LLM-powered extractor identifies:
- What was decided
- Why it was decided (rationale)
- Context and background
- Who made the decision
- Confidence score

### 3. Semantic Search

Using ChromaDB with sentence transformers (or OpenAI embeddings), find related decisions even when using different terminology.

### 4. Contradiction Detection

Automatically detects conflicts between decisions:
- **Direct contradictions**: Opposite choices (e.g., "use AWS" vs "use GCP")
- **Partial overlaps**: Some aspects conflict
- **Temporal conflicts**: Newer decisions should supersede older ones
- **Rationale conflicts**: Compatible decisions but inconsistent reasoning

Severity levels: `critical`, `high`, `medium`, `low`

### 5. Natural Language Queries

Ask questions like:
- "Why did we choose React over Vue?"
- "What infrastructure decisions have we made?"
- "Show me all hiring-related decisions"
- "Have we changed our cloud strategy?"

## Example Usage

### Adding Decisions Programmatically

```python
from models.decision import Decision, DecisionType, SourceType
from storage.vector_store import vector_store

decision = Decision(
    id="dec_001",
    title="Migrate to AWS from GCP",
    description="Decision to migrate all infrastructure to AWS by Q2 2024",
    rationale="AWS offers better pricing (30% cost reduction) and more mature services",
    context="After 6 months of evaluation and POC testing",
    decision_type=DecisionType.TECHNICAL,
    status="active",
    decision_makers=["Alice Chen", "Bob Smith"],
    source_type=SourceType.SLACK,
    source_id="C12345-1699900000",
    source_text="After reviewing proposals, we've decided to move forward with AWS...",
    confidence_score=0.95,
    tags=["infrastructure", "cloud", "migration"]
)

vector_store.add_decision(decision)
```

### Querying

```python
from api.query_engine import QueryEngine
import asyncio

async def query_kb():
    engine = QueryEngine()
    
    # Natural language query
    result = await engine.query("Why did we choose AWS?")
    print(result["answer"])
    print(f"Sources: {result['sources']}")
    print(f"Confidence: {result['confidence']:.0%}")
    
    # Get statistics
    stats = engine.get_stats()
    print(f"Total decisions: {stats['total_decisions']}")

asyncio.run(query_kb())
```

### Checking for Contradictions

```python
from detector.contradiction_detector import ContradictionDetector
import asyncio

async def check_contradictions():
    detector = ContradictionDetector()
    
    # Check a new decision against all existing ones
    contradictions = await detector.check_decision_against_all(new_decision)
    
    for c in contradictions:
        print(f"⚠️  {c.severity.upper()}: {c.conflict_description}")

asyncio.run(check_contradictions())
```

## Without OpenAI API Key

The system works without an OpenAI API key:
- ✅ Vector storage with local sentence transformers
- ✅ Semantic search
- ✅ Decision storage and retrieval
- ❌ LLM-powered decision extraction (requires API key)
- ❌ LLM-powered contradiction detection (requires API key)
- ❌ LLM-synthesized answers (falls back to formatted search results)

## Use Cases

1. **Onboarding**: New hires can understand why decisions were made
2. **Knowledge Retention**: Preserve context when employees leave
3. **Decision Auditing**: Track how and why strategies evolved
4. **Conflict Prevention**: Catch contradictory decisions early
5. **Meeting Efficiency**: Reduce repeated discussions of settled topics

## Author

**Mohamed El Haddioui** — Software & AI Engineer

[![LinkedIn](https://img.shields.io/badge/LinkedIn-Mohamed%20El%20Haddioui-0A66C2?logo=linkedin&logoColor=white)](https://www.linkedin.com/in/mohamed-el-haddioui-ba8ba8170/)
[![Portfolio](https://img.shields.io/badge/Portfolio-mohamedelhaddioui.netlify.app-0F172A?logo=netlify&logoColor=white)](https://mohamedelhaddioui.netlify.app/)
[![Email](https://img.shields.io/badge/Email-mohamedelhaddiouioffcile%40gmail.com-D14836?logo=gmail&logoColor=white)](mailto:mohamedelhaddiouioffcile@gmail.com)

## License

MIT
