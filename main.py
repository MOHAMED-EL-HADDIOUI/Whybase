"""Main entry point for Whybase — the institutional knowledge agent.

Fixes applied here:
- SW-05: ALL three ingesters are wired (Slack, Google Docs, meeting
  transcripts), each guarded by its config flag — previously only Slack
  was connected, so Docs and transcripts were never ingested by the agent.
- SW-02: cumulative counters and the last-ingestion timestamp persist to
  the SQLite state store, so restarts no longer reset them to zero.
- SW-13: log file rotates (5 MB x 3 backups) instead of growing forever;
  timestamps are timezone-aware (no deprecated utcnow).
"""

import asyncio
import logging
import signal
import sys
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from typing import List

from api.query_engine import QueryEngine
from config import config
from detector.contradiction_detector import ContradictionDetector
from ingestors.docs_ingestor import GoogleDocsIngester
from ingestors.slack_ingestor import SlackIngester
from ingestors.transcript_ingestor import MeetingTranscriptIngester
from models.decision import Document
from processors.decision_extractor import DecisionExtractor
from storage.state_store import state_store
from storage.vector_store import VectorStore

# SW-13: console + rotating file logging (no unbounded agent.log growth)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        RotatingFileHandler(
            "agent.log", maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
        ),
    ],
)
logger = logging.getLogger(__name__)


class WhybaseAgent:
    """Main agent orchestrating all components."""

    def __init__(self):
        logger.info("Initializing Whybase...")

        # Validate configuration
        try:
            config.validate()
        except ValueError as e:
            logger.warning(f"Configuration warning: {e}")

        # SW-05: wire every ingester its configuration enables
        self.slack_ingester = SlackIngester() if config.is_slack_enabled else None
        self.docs_ingester = GoogleDocsIngester() if config.is_google_docs_enabled else None
        self.transcript_ingester = MeetingTranscriptIngester()  # local dir, always available

        self.decision_extractor = DecisionExtractor()
        self.vector_store = VectorStore()
        self.contradiction_detector = ContradictionDetector()
        self.query_engine = QueryEngine()

        # State (SW-02: restore cumulative counters from the state store)
        self.running = False
        saved = state_store.load_json("agent", "counters", {}) or {}
        self.documents_processed = saved.get("documents_processed", 0)
        self.decisions_extracted = saved.get("decisions_extracted", 0)
        self.contradictions_found = saved.get("contradictions_found", 0)

        logger.info(
            "Agent initialized successfully "
            f"(slack={'on' if self.slack_ingester else 'off'}, "
            f"google_docs={'on' if self.docs_ingester else 'off'}, "
            f"transcripts=on)"
        )

    def _persist_counters(self) -> None:
        """Persist run counters + last-run timestamp (SW-02)."""
        state_store.save_json(
            "agent",
            "counters",
            {
                "documents_processed": self.documents_processed,
                "decisions_extracted": self.decisions_extracted,
                "contradictions_found": self.contradictions_found,
            },
        )
        state_store.set_kv(
            "agent", "last_ingestion_run", datetime.now(timezone.utc).isoformat()
        )

    # --------------------------------------------------------- collection --

    async def collect_documents(self) -> List[Document]:
        """Ingest from every enabled source (SW-05).

        A failure in one source is logged and skipped; it never blocks the
        other sources in the same cycle.
        """
        documents: List[Document] = []

        if self.slack_ingester:
            try:
                documents.extend(await self.slack_ingester.ingest_all_channels())
            except Exception as e:
                logger.error(f"Slack ingestion failed: {e}")

        if self.docs_ingester:
            try:
                documents.extend(await self.docs_ingester.ingest_all_folders())
            except Exception as e:
                logger.error(f"Google Docs ingestion failed: {e}")

        try:
            documents.extend(await self.transcript_ingester.ingest_all_transcripts())
        except Exception as e:
            logger.error(f"Transcript ingestion failed: {e}")

        return documents

    # ---------------------------------------------------------- processing --

    async def process_document(self, document: Document) -> int:
        """Process a single document: extract decisions and store them."""
        try:
            # Extract decisions
            decisions = await self.decision_extractor.extract_decisions(document)

            if decisions:
                # Store decisions in vector database
                added = self.vector_store.add_decisions(decisions)

                # Check new decisions for contradictions
                for decision in decisions:
                    contradictions = await self.contradiction_detector.check_decision_against_all(decision)
                    if contradictions:
                        self.contradictions_found += len(contradictions)

                        # Log contradiction alerts
                        for contradiction in contradictions:
                            logger.warning(
                                f"🚨 CONTRADICTION ALERT ({contradiction.severity.value}): "
                                f"Decision '{decision.title}' conflicts with decision ID {contradiction.decision_2_id}"
                            )
                            logger.warning(f"   Conflict: {contradiction.conflict_description}")

                self.decisions_extracted += len(decisions)
                logger.info(f"Processed document {document.id}: extracted {len(decisions)} decisions")
                return len(decisions)
            else:
                logger.debug(f"No decisions found in document {document.id}")
                return 0

        except Exception as e:
            logger.error(f"Error processing document {document.id}: {e}")
            return 0

    # ---------------------------------------------------------------- loops --

    async def ingestion_loop(self):
        """Continuous loop to ingest new documents from all sources."""
        logger.info("Starting ingestion loop...")

        while self.running:
            try:
                documents = await self.collect_documents()

                # Process each document
                for doc in documents:
                    await self.process_document(doc)

                self.documents_processed += len(documents)
                self._persist_counters()  # SW-02

                logger.info(
                    f"Ingestion cycle complete: {len(documents)} documents, "
                    f"total decisions: {self.decisions_extracted}, "
                    f"contradictions: {self.contradictions_found}"
                )

                # Wait before next cycle
                await asyncio.sleep(config.ingestion_interval_seconds)

            except Exception as e:
                logger.error(f"Error in ingestion loop: {e}")
                await asyncio.sleep(60)  # Wait 1 minute before retrying

    async def contradiction_check_loop(self):
        """Periodic loop to check for contradictions across all decisions."""
        logger.info("Starting contradiction check loop...")

        while self.running:
            try:
                # Wait for the specified interval
                await asyncio.sleep(config.contradiction_check_interval_seconds)

                if not self.running:
                    break

                logger.info("Running periodic contradiction check...")
                contradictions = await self.contradiction_detector.run_periodic_check()

                if contradictions:
                    self.contradictions_found += len(contradictions)
                    self._persist_counters()
                    logger.warning(f"Found {len(contradictions)} contradictions in periodic check")

                    # Group by severity (typed enum since AI-12)
                    by_severity = {}
                    for c in contradictions:
                        sev = c.severity.value
                        by_severity[sev] = by_severity.get(sev, 0) + 1

                    for severity, count in by_severity.items():
                        logger.warning(f"  - {severity}: {count}")

            except Exception as e:
                logger.error(f"Error in contradiction check loop: {e}")

    # --------------------------------------------------------------- lifecycle --

    async def start(self):
        """Start the agent."""
        logger.info("Starting Whybase...")
        self.running = True

        # Create tasks for concurrent loops. The ingestion loop always runs:
        # transcript ingestion needs no external config, and per-source
        # failures are contained inside collect_documents (SW-05).
        tasks = [
            asyncio.create_task(self.ingestion_loop()),
            asyncio.create_task(self.contradiction_check_loop()),
        ]

        # Wait for all tasks
        try:
            await asyncio.gather(*tasks)
        except asyncio.CancelledError:
            logger.info("Agent tasks cancelled")

    def stop(self):
        """Stop the agent."""
        logger.info("Stopping Whybase...")
        self.running = False

        if self.slack_ingester:
            self.slack_ingester.stop()
        if self.transcript_ingester:
            self.transcript_ingester.stop()

        self._persist_counters()
        logger.info(
            f"Agent stopped. Final stats: "
            f"{self.documents_processed} documents processed, "
            f"{self.decisions_extracted} decisions extracted, "
            f"{self.contradictions_found} contradictions found"
        )

    async def query(self, question: str) -> dict:
        """Query the knowledge base."""
        return await self.query_engine.query(question)

    def get_stats(self) -> dict:
        """Get current agent statistics."""
        kb_stats = self.query_engine.get_stats()
        return {
            "running": self.running,
            "documents_processed": self.documents_processed,
            "decisions_extracted": self.decisions_extracted,
            "contradictions_found": self.contradictions_found,
            "knowledge_base": kb_stats,
        }


async def main():
    """Main entry point."""
    # Create agent
    agent = WhybaseAgent()

    # Setup signal handlers
    def signal_handler(sig, frame):
        logger.info(f"Received signal {sig}")
        agent.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Start agent
    try:
        await agent.start()
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
    finally:
        agent.stop()


if __name__ == "__main__":
    asyncio.run(main())
