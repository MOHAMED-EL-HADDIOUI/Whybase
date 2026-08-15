"""Query engine for natural language queries about institutional decisions."""

import logging
from typing import List, Optional, Dict, Any
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
import json

from config import config
from storage.vector_store import vector_store
from models.decision import Decision

logger = logging.getLogger(__name__)


class QueryEngine:
    """Natural language query interface for the decision knowledge base."""
    
    def __init__(self):
        # Initialize LLM only if valid API key is provided
        self.llm_available = False
        self.chain = None
        
        if config.openai_api_key and config.openai_api_key != "your_openai_api_key_here":
            try:
                # Get LLM configuration from config (supports custom base_url)
                llm_config = config.llm_client_config
                
                self.llm = ChatOpenAI(
                    model=config.openai_model,
                    temperature=0.1,
                    **llm_config
                )
                self.prompt = ChatPromptTemplate.from_messages([
                    ("system", """You are an expert assistant for querying institutional knowledge and decisions.
Your role is to help users find and understand past decisions made by their organization.

When answering queries:
1. Use the provided context (relevant decisions from the knowledge base)
2. Be specific and cite which decisions you're referencing
3. If multiple related decisions exist, synthesize them into a coherent answer
4. If no relevant decisions are found, say so clearly
5. Include the rationale behind decisions when available - this is often most valuable
6. Mention who made the decision and when, if that information is available
7. Note any contradictions or changes in decisions over time

FORMAT YOUR ANSWERS LIKE THIS:
- Start with a direct answer to the question
- Provide supporting details from specific decisions
- Include the rationale/context for why decisions were made
- Mention related decisions if relevant
- Note any caveats or uncertainties

REMEMBER: The goal is to preserve institutional knowledge and prevent repeated mistakes."""),
                    
                    ("human", """User Question: {question}

Relevant Decisions from Knowledge Base:
{context}

Please provide a comprehensive answer based on the available decisions.""")
                ])
                
                self.chain = self.prompt | self.llm
                self.llm_available = True
                logger.info("LLM query synthesis enabled")
            except Exception as e:
                logger.warning(f"LLM setup failed: {e}. Using basic search results only.")
                self.llm_available = False
        else:
            logger.info("LLM query synthesis disabled (no API key). Using basic search.")
    
    async def query(self, question: str, n_results: int = 10) -> Dict[str, Any]:
        """Query the knowledge base with a natural language question."""
        try:
            # Search for relevant decisions
            search_results = vector_store.search_similar(
                query=question,
                n_results=n_results
            )
            
            if not search_results:
                return {
                    "answer": "I couldn't find any relevant decisions in the knowledge base. This might be a new topic or the decisions haven't been captured yet.",
                    "sources": [],
                    "confidence": 0.0
                }
            
            # Format context for LLM
            context_parts = []
            sources = []
            
            for i, result in enumerate(search_results, 1):
                metadata = result.get("metadata", {})
                context_parts.append(f"""
DECISION {i}:
- Title: {metadata.get('title', 'N/A')}
- Description: {metadata.get('description', 'N/A')}
- Rationale: {metadata.get('rationale', 'N/A')}
- Type: {metadata.get('decision_type', 'N/A')}
- Status: {metadata.get('status', 'N/A')}
- Decision Makers: {metadata.get('decision_makers', 'N/A')}
- Date: {metadata.get('created_at', 'N/A')}
- Tags: {metadata.get('tags', 'N/A')}
---""")
                
                sources.append({
                    "id": metadata.get("id"),
                    "title": metadata.get("title"),
                    "similarity": result.get("similarity", 0.0)
                })
            
            context = "\n".join(context_parts)
            
            # Generate answer using LLM if available
            if self.llm_available and self.chain:
                try:
                    response = await self.chain.ainvoke({
                        "question": question,
                        "context": context
                    })
                    
                    answer = response.content if hasattr(response, 'content') else str(response)
                except Exception as e:
                    logger.warning(f"LLM query failed: {e}. Falling back to search results.")
                    answer = self._format_search_results_as_answer(search_results)
            else:
                # Fallback: format search results as answer
                answer = self._format_search_results_as_answer(search_results)
            
            # Calculate average similarity as confidence proxy
            avg_similarity = sum(r.get("similarity", 0.0) for r in search_results) / len(search_results)
            
            return {
                "answer": answer,
                "sources": sources,
                "confidence": avg_similarity,
                "total_results": len(search_results)
            }
            
        except Exception as e:
            logger.error(f"Error processing query: {e}")
            return {
                "answer": f"I encountered an error while processing your query. Please try again.",
                "sources": [],
                "error": str(e)
            }
    
    def _format_search_results_as_answer(self, search_results: List[Dict[str, Any]]) -> str:
        """Format search results as a readable answer when LLM is not available."""
        if not search_results:
            return "No relevant decisions found in the knowledge base."
        
        parts = [f"Found {len(search_results)} relevant decision(s):\n"]
        
        for i, result in enumerate(search_results[:5], 1):
            metadata = result.get("metadata", {})
            title = metadata.get('title', 'Untitled')
            description = metadata.get('description', 'N/A')
            rationale = metadata.get('rationale', 'N/A')
            similarity = result.get("similarity", 0.0)
            
            parts.append(f"{i}. **{title}** (relevance: {similarity:.0%})")
            parts.append(f"   Description: {description}")
            if rationale and rationale != 'N/A':
                parts.append(f"   Rationale: {rationale}")
            parts.append("")
        
        if len(search_results) > 5:
            parts.append(f"... and {len(search_results) - 5} more decisions.")
        
        return "\n".join(parts)
    
    def search(self, query: str, n_results: int = 10) -> List[Dict[str, Any]]:
        """Simple semantic search without LLM synthesis."""
        return vector_store.search_similar(query, n_results)
    
    def get_decision_by_id(self, decision_id: str) -> Optional[Dict[str, Any]]:
        """Get a specific decision by ID."""
        return vector_store.get_decision(decision_id)
    
    def list_decisions(
        self, 
        limit: int = 20,
        decision_type: Optional[str] = None,
        status: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """List decisions with optional filters."""
        all_decisions = vector_store.get_all_decisions(limit=limit * 2)  # Get more to filter
        
        filtered = []
        for dec in all_decisions:
            metadata = dec.get("metadata", {})
            
            # Apply filters
            if decision_type and metadata.get("decision_type") != decision_type:
                continue
            if status and metadata.get("status") != status:
                continue
            
            filtered.append(dec)
            
            if len(filtered) >= limit:
                break
        
        return filtered
    
    def get_stats(self) -> Dict[str, Any]:
        """Get statistics about the knowledge base."""
        total_decisions = vector_store.count()
        all_decisions = vector_store.get_all_decisions(limit=10000)
        
        # Count by type
        by_type = {}
        by_status = {}
        by_source = {}
        
        for dec in all_decisions:
            metadata = dec.get("metadata", {})
            
            dtype = metadata.get("decision_type", "unknown")
            by_type[dtype] = by_type.get(dtype, 0) + 1
            
            status = metadata.get("status", "unknown")
            by_status[status] = by_status.get(status, 0) + 1
            
            source = metadata.get("source_type", "unknown")
            by_source[source] = by_source.get(source, 0) + 1
        
        return {
            "total_decisions": total_decisions,
            "by_type": by_type,
            "by_status": by_status,
            "by_source": by_source
        }


# Global query engine instance
query_engine = QueryEngine()
