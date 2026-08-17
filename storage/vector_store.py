"""Vector storage using ChromaDB for semantic search of decisions.

Fixes applied here:
- SW-06: decision ``context`` (plus source_url/source_text/stakeholders) is
  now persisted in metadata instead of being dropped.
- SW-08: list fields (decision_makers, tags, stakeholders,
  related_decision_ids) are stored as JSON strings — immune to values that
  contain commas. Confidence is stored as a native float.
- AI-07: the embedding backend/model is stamped into collection metadata at
  creation time; reopening a collection whose embedding space differs from
  the current config raises instead of silently corrupting similarity
  distances.
- SW-10: ``list_decisions`` pushes filters into the ChromaDB ``where``
  clause and paginates with limit/offset instead of over-fetching.
- AI-14: ``delete_by_source`` / ``delete_by_source_type`` enable per-source
  deletion (right-to-be-forgotten / stale-source cleanup).
"""

import json
import logging
from typing import List, Optional, Dict, Any
import chromadb
from chromadb.config import Settings
from chromadb.utils import embedding_functions

from config import config
from models.decision import Decision

logger = logging.getLogger(__name__)

LOCAL_EMBEDDING_MODEL = "all-MiniLM-L6-v2"
OPENAI_EMBEDDING_MODEL = "text-embedding-3-small"


def _parse_list(value: Any) -> List[str]:
    """Parse a list field from Chroma metadata.

    New records store JSON (``["a","b"]``); legacy records stored
    comma-joined strings. Both are handled here.
    """
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return [str(v) for v in value]
    text = str(value).strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return [str(v) for v in parsed]
        except json.JSONDecodeError:
            pass
    return [item for item in text.split(",") if item]


def _parse_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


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

        # Select the embedding backend. The choice is STAMPED into the
        # collection metadata (AI-07) because mixing embeddings in one
        # collection produces meaningless similarity distances.
        if config.uses_openai_embeddings:
            try:
                self.embedding_fn = embedding_functions.OpenAIEmbeddingFunction(
                    api_key=config.openai_api_key,
                    model_name=OPENAI_EMBEDDING_MODEL
                )
                self.embedding_backend = "openai"
                self.embedding_model = OPENAI_EMBEDDING_MODEL
                logger.info("Using OpenAI embeddings")
            except Exception as e:
                logger.warning(f"OpenAI embedding setup failed: {e}. Falling back to local embeddings.")
                self.embedding_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
                    model_name=LOCAL_EMBEDDING_MODEL
                )
                self.embedding_backend = "local"
                self.embedding_model = LOCAL_EMBEDDING_MODEL
        else:
            if config.openai_api_key and config.openai_base_url:
                logger.info("Using custom API endpoint - falling back to local embeddings for compatibility")
            self.embedding_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
                model_name=LOCAL_EMBEDDING_MODEL
            )
            self.embedding_backend = "local"
            self.embedding_model = LOCAL_EMBEDDING_MODEL
            logger.info("Using local Sentence Transformer embeddings")

        self.collection = self.client.get_or_create_collection(
            name=config.chroma_collection_name,
            embedding_function=self.embedding_fn,
            metadata={
                "hnsw:space": "cosine",  # Cosine similarity
                "embedding_backend": self.embedding_backend,
                "embedding_model": self.embedding_model,
            }
        )

        self._verify_embedding_compatibility()

        logger.info(f"Initialized vector store with collection: {config.chroma_collection_name}")

    def _verify_embedding_compatibility(self) -> None:
        """Refuse to open a collection embedded in a different space (AI-07).

        get_or_create_collection ignores the metadata arg when the collection
        already exists, so re-read the stored stamp and compare. Collections
        created before stamping have no record and are assumed compatible.
        """
        meta = self.collection.metadata or {}
        stored_backend = meta.get("embedding_backend")
        if stored_backend and stored_backend != self.embedding_backend:
            raise RuntimeError(
                f"Vector store collection '{config.chroma_collection_name}' was created with "
                f"'{stored_backend}' embeddings, but the current configuration uses "
                f"'{self.embedding_backend}'. Mixing embedding models corrupts similarity "
                f"search. Delete '{config.chroma_persist_directory}' to re-embed from scratch, "
                f"or restore the original environment."
            )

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

    def _build_metadata(self, decision: Decision) -> Dict[str, Any]:
        """Serialize a decision to Chroma metadata.

        Lists are JSON-encoded (SW-08); context/source fields included (SW-06).
        """
        metadata: Dict[str, Any] = {
            "id": decision.id,
            "title": decision.title,
            "description": decision.description,
            "rationale": decision.rationale,
            "context": decision.context,  # SW-06: previously dropped
            "decision_type": decision.decision_type.value,
            "status": decision.status.value,
            "decision_makers": json.dumps(decision.decision_makers),
            "stakeholders": json.dumps(decision.stakeholders),
            "tags": json.dumps(decision.tags),
            "source_type": decision.source_type.value,
            "source_id": decision.source_id,
            "source_text": decision.source_text[:4000],
            "created_at": decision.created_at.isoformat(),
            "confidence_score": float(decision.confidence_score),
            "embedding_backend": self.embedding_backend,
        }
        if decision.source_url:
            metadata["source_url"] = decision.source_url
        if decision.decision_date:
            metadata["decision_date"] = decision.decision_date.isoformat()
        if decision.related_decision_ids:
            metadata["related_decision_ids"] = json.dumps(decision.related_decision_ids)
        if decision.supersedes:
            metadata["supersedes"] = decision.supersedes
        return metadata

    def hydrate_metadata(self, metadata: Dict[str, Any]) -> Dict[str, Any]:
        """Convert stored Chroma metadata back into a rich decision dict.

        Handles both the new JSON encoding and legacy comma-joined records.
        """
        return {
            "id": metadata.get("id", ""),
            "title": metadata.get("title", ""),
            "description": metadata.get("description", ""),
            "rationale": metadata.get("rationale", ""),
            "context": metadata.get("context", ""),
            "decision_type": metadata.get("decision_type", "other"),
            "status": metadata.get("status", "active"),
            "decision_makers": _parse_list(metadata.get("decision_makers")),
            "stakeholders": _parse_list(metadata.get("stakeholders")),
            "tags": _parse_list(metadata.get("tags")),
            "source_type": metadata.get("source_type", ""),
            "source_id": metadata.get("source_id", ""),
            "source_url": metadata.get("source_url"),
            "source_text": metadata.get("source_text", ""),
            "created_at": metadata.get("created_at", ""),
            "decision_date": metadata.get("decision_date"),
            "confidence_score": _parse_float(metadata.get("confidence_score"), 0.0),
            "related_decision_ids": _parse_list(metadata.get("related_decision_ids")),
            "supersedes": metadata.get("supersedes"),
        }

    def add_decision(self, decision: Decision) -> bool:
        """Add a decision to the vector store.

        Raises on failure instead of returning False — callers must never
        mistake a failed write for a successful one.
        """
        text = self._create_document_text(decision)
        metadata = self._build_metadata(decision)

        self.collection.upsert(
            ids=[decision.id],
            documents=[text],
            metadatas=[metadata]
        )

        logger.debug(f"Added decision to vector store: {decision.id}")
        return True

    def add_decisions(self, decisions: List[Decision]) -> int:
        """Add multiple decisions to the vector store in batched upserts.

        A failed batch falls back to per-item upserts so one bad record
        cannot sink the rest; per-item failures are logged and skipped.
        """
        if not decisions:
            return 0

        batch_size = 1000
        success_count = 0
        for start in range(0, len(decisions), batch_size):
            batch = decisions[start:start + batch_size]
            try:
                self.collection.upsert(
                    ids=[d.id for d in batch],
                    documents=[self._create_document_text(d) for d in batch],
                    metadatas=[self._build_metadata(d) for d in batch],
                )
                success_count += len(batch)
            except Exception as e:
                logger.error(
                    f"Batch upsert failed ({start}..{start + len(batch)}): {e}; "
                    "falling back to per-item upserts",
                    exc_info=True,
                )
                for decision in batch:
                    try:
                        self.add_decision(decision)
                        success_count += 1
                    except Exception:
                        continue  # add_decision path already logged via batch error

        logger.info(f"Added {success_count}/{len(decisions)} decisions to vector store")
        return success_count

    @staticmethod
    def _format_query_results(results: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Normalize a Chroma query response into result dicts."""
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

    def search_similar(
        self,
        query: str,
        n_results: int = 5,
        filter_metadata: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """Search for decisions similar to the query.

        Raises on failure — an internal error must not masquerade as
        "no results".
        """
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
        return self._format_query_results(results)

    def find_related_decisions(
        self,
        decision: Decision,
        n_results: int = 5
    ) -> List[Dict[str, Any]]:
        """Find decisions related to a given decision.

        Reuses the decision's stored embedding when available so periodic
        sweeps don't re-embed every decision on every run; falls back to a
        text query for decisions not yet in the store.
        """
        results = None
        try:
            stored = self.collection.get(
                ids=[decision.id], include=["embeddings"]
            )
            embeddings = stored.get("embeddings") if stored else None
            if embeddings and stored["ids"] and embeddings[0] is not None:
                embedding = embeddings[0]
                if hasattr(embedding, "tolist"):
                    embedding = embedding.tolist()
                results = self.collection.query(
                    query_embeddings=[embedding],
                    n_results=n_results + 1,
                    include=["documents", "metadatas", "distances"],
                )
        except Exception as e:
            logger.warning(
                f"Stored-vector lookup failed for {decision.id}: {e}; "
                "falling back to text query"
            )

        if results is not None:
            formatted = self._format_query_results(results)
        else:
            query_text = self._create_document_text(decision)
            formatted = self.search_similar(query_text, n_results + 1)

        # Filter out the original decision
        related = [r for r in formatted if r["id"] != decision.id][:n_results]
        return related

    def get_decision(self, decision_id: str) -> Optional[Dict[str, Any]]:
        """Get a specific decision by ID (None when absent; raises on error)."""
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

    def delete_decision(self, decision_id: str) -> bool:
        """Delete a decision from the vector store (raises on failure)."""
        self.collection.delete(ids=[decision_id])
        logger.debug(f"Deleted decision from vector store: {decision_id}")
        return True

    def delete_by_source(self, source_id: str) -> int:
        """Delete all decisions extracted from a given source (AI-14).

        Returns the number of decisions removed. Raises on internal failure
        so a store error is never reported as "nothing to delete".
        """
        matching = self.collection.get(where={"source_id": {"$eq": source_id}})
        if not matching or not matching["ids"]:
            return 0
        self.collection.delete(ids=matching["ids"])
        logger.info(f"Deleted {len(matching['ids'])} decisions from source {source_id}")
        return len(matching["ids"])

    def delete_by_source_type(self, source_type: str) -> int:
        """Delete all decisions from a source type (e.g. 'slack')."""
        matching = self.collection.get(where={"source_type": {"$eq": source_type}})
        if not matching or not matching["ids"]:
            return 0
        self.collection.delete(ids=matching["ids"])
        logger.info(f"Deleted {len(matching['ids'])} decisions from source type {source_type}")
        return len(matching["ids"])

    def get_ids_by_source(self, source_id: str) -> List[str]:
        """Ids of every decision extracted from one source document."""
        matching = self.collection.get(where={"source_id": {"$eq": source_id}})
        return list(matching["ids"]) if matching and matching["ids"] else []

    def get_ids_by_source_type(self, source_type: str) -> List[str]:
        """Ids of every decision from one source type (e.g. 'slack')."""
        matching = self.collection.get(where={"source_type": {"$eq": source_type}})
        return list(matching["ids"]) if matching and matching["ids"] else []

    def get_all_decisions(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Get all decisions from the vector store (raises on failure)."""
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

    def list_decisions(
        self,
        limit: int = 50,
        offset: int = 0,
        decision_type: Optional[str] = None,
        status: Optional[str] = None,
        source_type: Optional[str] = None,
    ) -> Dict[str, Any]:
        """List decisions with server-side filters and pagination (SW-10).

        Filters are pushed into the ChromaDB ``where`` clause so results are
        exact, not an over-fetched slice. Returns ``{"decisions", "total"}``
        with hydrated metadata.
        """
        where_clause = None
        conditions = []
        if decision_type:
            conditions.append({"decision_type": {"$eq": decision_type}})
        if status:
            conditions.append({"status": {"$eq": status}})
        if source_type:
            conditions.append({"source_type": {"$eq": source_type}})
        if conditions:
            where_clause = {"$and": conditions} if len(conditions) > 1 else conditions[0]

        try:
            # Total matching count (metadata only, cheap)
            count_result = self.collection.get(
                where=where_clause,
                include=[],
            )
            total = len(count_result["ids"]) if count_result and count_result["ids"] else 0

            result = self.collection.get(
                where=where_clause,
                include=["documents", "metadatas"],
                limit=limit,
                offset=offset,
            )
        except Exception as e:
            logger.error(f"Error listing decisions: {e}", exc_info=True)
            raise

        decisions = []
        if result and result["ids"]:
            for i, doc_id in enumerate(result["ids"]):
                decisions.append({
                    "id": doc_id,
                    "metadata": self.hydrate_metadata(
                        result["metadatas"][i] if result["metadatas"] else {}
                    ),
                    "document": result["documents"][i] if result["documents"] else ""
                })

        return {"decisions": decisions, "total": total}

    def get_metadata_facets(self) -> Dict[str, Dict[str, int]]:
        """Count decisions by type/status/source in one metadata-only scan.

        More efficient than fetching full documents (SW-07). Raises on
        failure so statistics never silently report zeros.
        """
        result = self.collection.get(include=["metadatas"])
        by_type: Dict[str, int] = {}
        by_status: Dict[str, int] = {}
        by_source: Dict[str, int] = {}
        if result and result["metadatas"]:
            for metadata in result["metadatas"]:
                dtype = metadata.get("decision_type", "unknown")
                by_type[dtype] = by_type.get(dtype, 0) + 1
                status = metadata.get("status", "unknown")
                by_status[status] = by_status.get(status, 0) + 1
                source = metadata.get("source_type", "unknown")
                by_source[source] = by_source.get(source, 0) + 1
        return {"by_type": by_type, "by_status": by_status, "by_source": by_source}

    def count(self) -> int:
        """Get the total number of decisions in the store."""
        return self.collection.count()

    def reset(self):
        """Reset the vector store (delete all data)."""
        self.client.delete_collection(config.chroma_collection_name)
        self.collection = self.client.create_collection(
            name=config.chroma_collection_name,
            embedding_function=self.embedding_fn,
            metadata={
                "hnsw:space": "cosine",
                "embedding_backend": self.embedding_backend,
                "embedding_model": self.embedding_model,
            }
        )
        logger.warning("Vector store has been reset")


# Global vector store instance
vector_store = VectorStore()
