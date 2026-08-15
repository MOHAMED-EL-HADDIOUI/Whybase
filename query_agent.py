"""Query script for interacting with the Institutional Knowledge Agent."""

import asyncio
import sys
import os

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import config
from api.query_engine import query_engine
from storage.vector_store import vector_store


def print_decision(decision: dict, index: int = None):
    """Pretty print a decision."""
    metadata = decision.get("metadata", {})
    
    if index:
        print(f"\n{'='*60}")
        print(f"DECISION {index}: {metadata.get('title', 'N/A')}")
        print(f"{'='*60}")
    else:
        print(f"\n{'='*60}")
        print(f"DECISION: {metadata.get('title', 'N/A')}")
        print(f"{'='*60}")
    
    print(f"ID: {metadata.get('id', 'N/A')}")
    print(f"Type: {metadata.get('decision_type', 'N/A')}")
    print(f"Status: {metadata.get('status', 'N/A')}")
    print(f"Description: {metadata.get('description', 'N/A')}")
    print(f"Rationale: {metadata.get('rationale', 'N/A')}")
    print(f"Decision Makers: {metadata.get('decision_makers', 'N/A')}")
    print(f"Date: {metadata.get('created_at', 'N/A')}")
    print(f"Tags: {metadata.get('tags', 'N/A')}")
    print(f"Source: {metadata.get('source_type', 'N/A')}")
    
    if "similarity" in decision:
        print(f"Similarity: {decision['similarity']:.2%}")


async def interactive_query():
    """Run an interactive query session."""
    print("\n" + "="*60)
    print("INSTITUTIONAL KNOWLEDGE AGENT - Query Interface")
    print("="*60)
    print("\nCommands:")
    print("  - Type your question and press Enter to query")
    print("  - 'stats' - Show knowledge base statistics")
    print("  - 'list' - List all decisions")
    print("  - 'search <query>' - Semantic search without LLM synthesis")
    print("  - 'quit' or 'exit' - Exit the program\n")
    
    while True:
        try:
            user_input = input("\n🤔 Your question: ").strip()
            
            if not user_input:
                continue
            
            if user_input.lower() in ['quit', 'exit']:
                print("\nGoodbye! 👋\n")
                break
            
            if user_input.lower() == 'stats':
                stats = query_engine.get_stats()
                print("\n📊 Knowledge Base Statistics:")
                print(f"   Total Decisions: {stats['total_decisions']}")
                print(f"   By Type: {stats['by_type']}")
                print(f"   By Status: {stats['by_status']}")
                print(f"   By Source: {stats['by_source']}")
                continue
            
            if user_input.lower() == 'list':
                decisions = query_engine.list_decisions(limit=10)
                if not decisions:
                    print("\nNo decisions found in the knowledge base.")
                else:
                    print(f"\nFound {len(decisions)} decisions:")
                    for i, dec in enumerate(decisions, 1):
                        print_decision(dec, i)
                continue
            
            if user_input.lower().startswith('search '):
                search_query = user_input[7:].strip()
                results = query_engine.search(search_query, n_results=5)
                if not results:
                    print("\nNo results found.")
                else:
                    print(f"\nFound {len(results)} results:")
                    for i, result in enumerate(results, 1):
                        print_decision(result, i)
                continue
            
            # Regular query
            print("\n🔍 Searching knowledge base...")
            result = await query_engine.query(user_input)
            
            print("\n" + "="*60)
            print("ANSWER:")
            print("="*60)
            print(result.get("answer", "No answer generated."))
            
            # Show sources
            sources = result.get("sources", [])
            if sources:
                print(f"\n📚 Sources ({len(sources)} decisions referenced):")
                for source in sources[:5]:  # Show top 5
                    print(f"   - {source.get('title', 'N/A')} (similarity: {source.get('similarity', 0):.2%})")
                
                if len(sources) > 5:
                    print(f"   ... and {len(sources) - 5} more")
            
            print(f"\nConfidence: {result.get('confidence', 0):.2%}")
            print(f"Total Results: {result.get('total_results', 0)}")
            
        except KeyboardInterrupt:
            print("\n\nInterrupted. Type 'exit' to quit.\n")
        except Exception as e:
            print(f"\n❌ Error: {e}\n")


async def single_query(question: str):
    """Run a single query and exit."""
    print(f"\nQuestion: {question}\n")
    result = await query_engine.query(question)
    
    print(result.get("answer", "No answer generated."))
    
    sources = result.get("sources", [])
    if sources:
        print(f"\n📚 Sources:")
        for source in sources:
            print(f"   - {source.get('title', 'N/A')} (similarity: {source.get('similarity', 0):.2%})")


def add_sample_decisions():
    """Add sample decisions for testing."""
    from models.decision import Decision, DecisionType, DecisionStatus, SourceType
    from datetime import datetime
    
    sample_decisions = [
        Decision(
            id="dec_sample_001",
            title="Migrate to AWS from GCP",
            description="Decision to migrate all infrastructure from Google Cloud Platform to Amazon Web Services by Q2 2024",
            rationale="AWS offers better pricing for our workload (30% cost reduction), more mature services in our region, and better integration with our existing monitoring tools. The team also has more experience with AWS.",
            context="After 6 months of evaluation and POC testing, the infrastructure team recommended migration. Discussion happened in multiple architecture review meetings.",
            decision_type=DecisionType.TECHNICAL,
            status=DecisionStatus.ACTIVE,
            decision_makers=["Alice Chen", "Bob Smith"],
            source_type=SourceType.SLACK,
            source_id="C12345-1699900000",
            source_text="After reviewing the proposals, we've decided to move forward with AWS migration...",
            confidence_score=0.95,
            tags=["infrastructure", "cloud", "migration", "aws"]
        ),
        Decision(
            id="dec_sample_002",
            title="Adopt React for Frontend Development",
            description="All new frontend projects should use React as the primary framework",
            rationale="React has the largest ecosystem, best hiring pool, and aligns with our team's expertise. Vue was considered but React's enterprise support is superior.",
            context="Frontend guild discussion about standardizing our tech stack across teams.",
            decision_type=DecisionType.TECHNICAL,
            status=DecisionStatus.ACTIVE,
            decision_makers=["Carol White", "David Lee"],
            source_type=SourceType.GOOGLE_DOCS,
            source_id="doc_frontend_standards",
            source_text="The guild has decided to standardize on React...",
            confidence_score=0.92,
            tags=["frontend", "react", "standards"]
        ),
        Decision(
            id="dec_sample_003",
            title="Implement 4-day work week trial",
            description="Trial 32-hour work week (4 days) for 6 months starting January 2024",
            rationale="Improve work-life balance, reduce burnout, and increase productivity. Several tech companies have shown positive results with similar programs.",
            context="HR initiative following employee satisfaction survey results showing high stress levels.",
            decision_type=DecisionType.PROCESS,
            status=DecisionStatus.ACTIVE,
            decision_makers=["Emma Johnson", "HR Team"],
            source_type=SourceType.MEETING_TRANSCRIPT,
            source_id="meeting_all_hands_nov_2023",
            source_text="We're excited to announce a 4-day work week trial...",
            confidence_score=0.98,
            tags=["hr", "work-life-balance", "policy"]
        ),
        Decision(
            id="dec_sample_004",
            title="Use PostgreSQL for all new services",
            description="Standardize on PostgreSQL as the default database for all new microservices",
            rationale="PostgreSQL provides the best balance of features, performance, and operational simplicity. MongoDB caused issues with data consistency in the past.",
            context="Database standards discussion after MongoDB data inconsistency incidents.",
            decision_type=DecisionType.TECHNICAL,
            status=DecisionStatus.ACTIVE,
            decision_makers=["Frank Zhang", "Architecture Team"],
            source_type=SourceType.SLACK,
            source_id="C67890-1699950000",
            source_text="Going forward, all new services should use PostgreSQL...",
            confidence_score=0.90,
            tags=["database", "postgresql", "standards", "architecture"]
        ),
        Decision(
            id="dec_sample_005",
            title="Focus on Enterprise customers for Q1 2024",
            description="Sales and product priorities should focus on enterprise customer segment",
            rationale="Enterprise deals have 5x higher LTV and provide more stable revenue. SMB segment is too competitive with our current resources.",
            context="Q4 2023 business review showed enterprise segment outperforming SMB.",
            decision_type=DecisionType.STRATEGIC,
            status=DecisionStatus.ACTIVE,
            decision_makers=["Grace Kim", "Executive Team"],
            source_type=SourceType.MEETING_TRANSCRIPT,
            source_id="meeting_board_q4_2023",
            source_text="Our strategy for Q1 will be to double down on enterprise...",
            confidence_score=0.96,
            tags=["strategy", "sales", "enterprise"]
        )
    ]
    
    count = vector_store.add_decisions(sample_decisions)
    print(f"✅ Added {count} sample decisions to the knowledge base.")
    return count


def main():
    """Main entry point for query script."""
    if len(sys.argv) > 1:
        command = sys.argv[1].lower()
        
        if command == '--add-samples':
            add_sample_decisions()
            return
        
        if command == '--reset':
            from storage.vector_store import vector_store as vs
            vs.reset()
            print("✅ Vector store has been reset.")
            return
    
    # Check if we should add samples for first run
    if vector_store.count() == 0:
        print("\n📭 Knowledge base is empty. Adding sample decisions for demonstration...\n")
        add_sample_decisions()
    
    if len(sys.argv) > 1:
        # Single query mode
        question = " ".join(sys.argv[1:])
        asyncio.run(single_query(question))
    else:
        # Interactive mode
        asyncio.run(interactive_query())


if __name__ == "__main__":
    main()
