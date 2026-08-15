"""Vector storage using ChromaDB for semantic search of decisions."""

import logging
from typing import List, Optional, Dict, Any
import chromadb
from chromadb.config import Settings
from chromadb.utils import embedding_functions

from config import config
from models.decision import Decision

logger = logging.getLogger(__name__)


class VectorStore:
    """ChromaDB-based vector store for semantic search of decisions."""
    
    def __init__(self):
        # Initialize ChromaDB client with persistence
        self.client = chromadb.PersistentClient(
            path=config.chroma_persist_directory,
            settings=Settings(
                anonymized_telemetry=False,
                allow_reset=True
            )
        )
        
        # Create or get collection
        # Use OpenAI embeddings if API key is available and valid, otherwise use default
        if config.openai_api_key and config.openai_api_key != "your_openai_api_key_here":
            try:
                # Check if using custom base URL (OpenAI-compatible API)
                if config.openai_base_url:
                    # For custom APIs, use sentence transformers to avoid compatibility issues
                    logger.info("Using custom API endpoint - falling back to local embeddings for compatibility")
                    self.embedding_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
                        model_name="all-MiniLM-L6-v2"
                    )
                else:
                    self.embedding_fn = embedding_functions.OpenAIEmbeddingFunction(
                        api_key=config.openai_api_key,
                        model_name="text-embedding-3-small"
                    )
                    logger.info("Using OpenAI embeddings")
            except Exception as e:
                logger.warning(f"OpenAI embedding setup failed: {e}. Falling back to local embeddings.")
                self.embedding_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
                    model_name="all-MiniLM-L6-v2"
                )
        else:
            # Default sentence transformer embeddings (local, no API key needed)
            self.embedding_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
                model_name="all-MiniLM-L6-v2"
            )
            logger.info("Using local Sentence Transformer embeddings")
        
        self.collection = self.client.get_or_create_collection(
            name=config.chroma_collection_name,
            embedding_function=self.embedding_fn,
            metadata={"hnsw:space": "cosine"}  # Cosine similarity
        )
        
        logger.info(f"Initialized vector store with collection: {config.chroma_collection_name}")
    
    def _create_document_text(self, decision: Decision) -> str:
        """Create a searchable text representation of a decision."""
        return f"""
Title: {decision.title}
Description: {decision.description}
Rationale: {decision.rationale}
Context: {decision.context}
Type: {decision.decision_type.value}
Tags: {', '.join(decision.tags)}
Decision Makers: {', '.join(decision.decision_makers)}
""".strip()
    
    def add_decision(self, decision: Decision) -> bool:
        """Add a decision to the vector store."""
        try:
            text = self._create_document_text(decision)
            
            # Store decision as metadata
            metadata = {
                "id": decision.id,
                "title": decision.title,
                "description": decision.description,
                "rationale": decision.rationale,
                "decision_type": decision.decision_type.value,
                "status": decision.status.value,
                "decision_makers": ",".join(decision.decision_makers),
                "tags": ",".join(decision.tags),
                "source_type": decision.source_type.value,
                "source_id": decision.source_id,
                "created_at": decision.created_at.isoformat(),
                "confidence_score": str(decision.confidence_score)
            }
            
            # Add to collection
            self.collection.upsert(
                ids=[decision.id],
                documents=[text],
                metadatas=[metadata]
            )
            
            logger.debug(f"Added decision to vector store: {decision.id}")
            return True
            
        except Exception as e:
            logger.error(f"Error adding decision to vector store: {e}")
            return False
    
    def add_decisions(self, decisions: List[Decision]) -> int:
        """Add multiple decisions to the vector store."""
        success_count = 0
        
        for decision in decisions:
            if self.add_decision(decision):
                success_count += 1
        
        logger.info(f"Added {success_count}/{len(decisions)} decisions to vector store")
        return success_count
    
    def search_similar(
        self, 
        query: str, 
        n_results: int = 5,
        filter_metadata: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """Search for decisions similar to the query."""
        try:
            where_clause = None
            if filter_metadata:
                # Build ChromaDB where clause from metadata filters
                where_conditions = []
                for key, value in filter_metadata.items():
                    where_conditions.append({key: {"$eq": value}})
                if where_conditions:
                    where_clause = {"$and": where_conditions} if len(where_conditions) > 1 else where_conditions[0]
            
            results = self.collection.query(
                query_texts=[query],
                n_results=n_results,
                where=where_clause,
                include=["documents", "metadatas", "distances"]
            )
            
            # Format results
            formatted_results = []
            if results and results["ids"] and results["ids"][0]:
                for i, doc_id in enumerate(results["ids"][0]):
                    result = {
                        "id": doc_id,
                        "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                        "document": results["documents"][0][i] if results["documents"] else "",
                        "distance": results["distances"][0][i] if results["distances"] else 0.0,
                        "similarity": 1.0 - results["distances"][0][i] if results["distances"] else 1.0
                    }
                    formatted_results.append(result)
            
            return formatted_results
            
        except Exception as e:
            logger.error(f"Error searching vector store: {e}")
            return []
    
    def find_related_decisions(
        self, 
        decision: Decision, 
        n_results: int = 5
    ) -> List[Dict[str, Any]]:
        """Find decisions related to a given decision."""
        query_text = self._create_document_text(decision)
        
        # Search excluding the decision itself
        results = self.search_similar(query_text, n_results + 1)
        
        # Filter out the original decision
        related = [r for r in results if r["id"] != decision.id][:n_results]
        
        return related
    
    def get_decision(self, decision_id: str) -> Optional[Dict[str, Any]]:
        """Get a specific decision by ID."""
        try:
            result = self.collection.get(
                ids=[decision_id],
                include=["documents", "metadatas"]
            )
            
            if result and result["ids"] and result["ids"][0]:
                return {
                    "id": result["ids"][0],
                    "metadata": result["metadatas"][0] if result["metadatas"] else {},
                    "document": result["documents"][0] if result["documents"] else ""
                }
            return None
            
        except Exception as e:
            logger.error(f"Error getting decision {decision_id}: {e}")
            return None
    
    def delete_decision(self, decision_id: str) -> bool:
        """Delete a decision from the vector store."""
        try:
            self.collection.delete(ids=[decision_id])
            logger.debug(f"Deleted decision from vector store: {decision_id}")
            return True
        except Exception as e:
            logger.error(f"Error deleting decision {decision_id}: {e}")
            return False
    
    def get_all_decisions(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Get all decisions from the vector store."""
        try:
            result = self.collection.get(
                include=["documents", "metadatas"],
                limit=limit
            )
            
            decisions = []
            if result and result["ids"]:
                for i, doc_id in enumerate(result["ids"]):
                    decisions.append({
                        "id": doc_id,
                        "metadata": result["metadatas"][i] if result["metadatas"] else {},
                        "document": result["documents"][i] if result["documents"] else ""
                    })
            
            return decisions
            
        except Exception as e:
            logger.error(f"Error getting all decisions: {e}")
            return []
    
    def count(self) -> int:
        """Get the total number of decisions in the store."""
        return self.collection.count()
    
    def reset(self):
        """Reset the vector store (delete all data)."""
        self.client.delete_collection(config.chroma_collection_name)
        self.collection = self.client.create_collection(
            name=config.chroma_collection_name,
            embedding_function=self.embedding_fn
        )
        logger.warning("Vector store has been reset")


# Global vector store instance
vector_store = VectorStore()
