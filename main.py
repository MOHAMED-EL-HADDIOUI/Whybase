"""Main entry point for the Institutional Knowledge Agent."""

import asyncio
import logging
import signal
import sys
from datetime import datetime
from typing import Optional

from config import config
from models.decision import Document, SourceType
from ingestors.slack_ingestor import SlackIngester
from processors.decision_extractor import DecisionExtractor
from storage.vector_store import VectorStore
from detector.contradiction_detector import ContradictionDetector
from api.query_engine import QueryEngine

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('agent.log')
    ]
)
logger = logging.getLogger(__name__)


class InstitutionalKnowledgeAgent:
    """Main agent orchestrating all components."""
    
    def __init__(self):
        logger.info("Initializing Institutional Knowledge Agent...")
        
        # Validate configuration
        try:
            config.validate()
        except ValueError as e:
            logger.warning(f"Configuration warning: {e}")
        
        # Initialize components
        self.slack_ingester = SlackIngester() if config.is_slack_enabled else None
        self.decision_extractor = DecisionExtractor()
        self.vector_store = VectorStore()
        self.contradiction_detector = ContradictionDetector()
        self.query_engine = QueryEngine()
        
        # State
        self.running = False
        self.documents_processed = 0
        self.decisions_extracted = 0
        self.contradictions_found = 0
        
        logger.info("Agent initialized successfully")
    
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
                                f"🚨 CONTRADICTION ALERT ({contradiction.severity}): "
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
    
    async def ingestion_loop(self):
        """Continuous loop to ingest new documents."""
        if not self.slack_ingester:
            logger.info("Slack ingester not configured. Skipping ingestion loop.")
            return
        
        logger.info("Starting ingestion loop...")
        
        while self.running:
            try:
                # Ingest from all channels
                documents = await self.slack_ingester.ingest_all_channels()
                
                # Process each document
                for doc in documents:
                    await self.process_document(doc)
                
                self.documents_processed += len(documents)
                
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
                    logger.warning(f"Found {len(contradictions)} contradictions in periodic check")
                    
                    # Group by severity
                    by_severity = {}
                    for c in contradictions:
                        sev = c.severity
                        by_severity[sev] = by_severity.get(sev, 0) + 1
                    
                    for severity, count in by_severity.items():
                        logger.warning(f"  - {severity}: {count}")
                
            except Exception as e:
                logger.error(f"Error in contradiction check loop: {e}")
    
    async def start(self):
        """Start the agent."""
        logger.info("Starting Institutional Knowledge Agent...")
        self.running = True
        
        # Create tasks for concurrent loops
        tasks = []
        
        if self.slack_ingester:
            tasks.append(asyncio.create_task(self.ingestion_loop()))
        
        tasks.append(asyncio.create_task(self.contradiction_check_loop()))
        
        # Wait for all tasks
        try:
            await asyncio.gather(*tasks)
        except asyncio.CancelledError:
            logger.info("Agent tasks cancelled")
    
    def stop(self):
        """Stop the agent."""
        logger.info("Stopping Institutional Knowledge Agent...")
        self.running = False
        
        if self.slack_ingester:
            self.slack_ingester.stop()
        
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
            "knowledge_base": kb_stats
        }


async def main():
    """Main entry point."""
    # Create agent
    agent = InstitutionalKnowledgeAgent()
    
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
