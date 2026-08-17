"""Meeting transcript ingestion module for capturing decisions from video calls.

Fixes applied here:
- SW-12: ``.docx`` transcripts are now parsed with python-docx (previously
  detected but never parsed), and the folder watcher honors a stop flag.
- SW-02: processed-file markers persist in the SQLite state store, so
  restarts no longer re-ingest every transcript in the folder.
- SW-13: timezone-aware timestamps (no deprecated ``utcnow``).
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from models.decision import Document, SourceType
from storage.state_store import state_store

logger = logging.getLogger(__name__)

MARKER_SOURCE = "transcripts"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class MeetingTranscriptIngester:
    """Ingests meeting transcripts from Zoom/Google Meet exports."""

    def __init__(self, transcript_folder: Optional[str] = None):
        from config import config  # local import: avoid import cycle at module load

        self.transcript_folder = Path(
            transcript_folder or config.transcript_directory
        )
        self._running = True

        # In-memory mirror of the durable marker set (fast skip checks)
        self.processed_files: set[str] = set()

        # Create folder if it doesn't exist
        if not self.transcript_folder.exists():
            self.transcript_folder.mkdir(parents=True, exist_ok=True)
            logger.info(f"Created transcript folder: {self.transcript_folder}")

        logger.info(
            f"Meeting transcript ingester initialized. Watching: {self.transcript_folder}"
        )

    # ------------------------------------------------------------- markers --

    def _was_processed(self, file_path: Path) -> bool:
        """Check the durable processed marker (SW-02)."""
        key = f"{file_path.name}:{file_path.stat().st_mtime}"
        if key in self.processed_files:
            return True
        return state_store.is_processed(MARKER_SOURCE, key)

    def _mark_processed(self, file_path: Path) -> None:
        key = f"{file_path.name}:{file_path.stat().st_mtime}"
        self.processed_files.add(key)
        state_store.mark_processed(MARKER_SOURCE, key)

    # ------------------------------------------------------------- parsers --

    def parse_zoom_transcript(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """Parse a Zoom transcript file (JSON format)."""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            # Zoom JSON transcript structure
            title = data.get("title", "Untitled Meeting")
            meeting_id = data.get("meetingId", file_path.stem)
            participants = data.get("participants", [])

            # Extract chat messages and speaker content
            content_parts = [
                f"Meeting: {title}\nParticipants: {', '.join(participants)}\n\n"
            ]

            for message in data.get("messages", []):
                speaker = message.get("speaker", "Unknown")
                text = message.get("text", "")
                timestamp = message.get("timestamp", "")
                content_parts.append(f"[{timestamp}] {speaker}: {text}\n")

            content = "".join(content_parts)

            return {
                "content": content,
                "metadata": {
                    "title": title,
                    "meeting_id": meeting_id,
                    "participants": participants,
                    "duration_minutes": data.get("duration", 0),
                    "date": data.get("date", ""),
                    "source_format": "zoom_json",
                },
            }

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse Zoom transcript {file_path}: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error parsing Zoom transcript {file_path}: {e}")
            return None

    def parse_zoom_txt_transcript(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """Parse a Zoom transcript file (TXT format)."""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                lines = f.readlines()

            content = "".join(lines)

            # Try to extract metadata from first few lines
            metadata: Dict[str, Any] = {"source_format": "zoom_txt"}
            for line in lines[:20]:
                if line.startswith("Meeting name:"):
                    metadata["title"] = line.split(":", 1)[1].strip()
                elif line.startswith("Meeting ID:"):
                    metadata["meeting_id"] = line.split(":", 1)[1].strip()
                elif line.startswith("Date:"):
                    metadata["date"] = line.split(":", 1)[1].strip()

            return {"content": content, "metadata": metadata}

        except Exception as e:
            logger.error(f"Error parsing Zoom TXT transcript {file_path}: {e}")
            return None

    def parse_google_meet_transcript(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """Parse a Google Meet transcript file (plain text)."""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()

            metadata: Dict[str, Any] = {
                "source_format": "google_meet_txt",
                "filename": file_path.name,
            }

            # Try to extract meeting info from content
            lines = content.split("\n")[:30]
            for line in lines:
                if "Meeting code:" in line:
                    metadata["meeting_code"] = line.split(":", 1)[1].strip()
                elif "Joined:" in line:
                    metadata["date"] = line.split(":", 1)[1].strip()

            return {"content": content, "metadata": metadata}

        except Exception as e:
            logger.error(f"Error parsing Google Meet transcript {file_path}: {e}")
            return None

    def parse_docx_transcript(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """Parse a .docx transcript export (SW-12: python-docx)."""
        try:
            from docx import Document as DocxDocument
        except ImportError:
            logger.warning(
                "python-docx is not installed; .docx transcripts cannot be "
                "parsed. Run: pip install python-docx"
            )
            return None

        try:
            docx = DocxDocument(str(file_path))
            paragraphs = [p.text for p in docx.paragraphs if p.text.strip()]
            content = "\n".join(paragraphs)

            metadata: Dict[str, Any] = {
                "source_format": "docx",
                "filename": file_path.name,
            }

            # Meeting metadata often appears in the first lines of the export
            for line in paragraphs[:30]:
                if line.startswith("Meeting name:") or line.startswith("Title:"):
                    metadata["title"] = line.split(":", 1)[1].strip()
                elif line.startswith("Date:") or line.startswith("Joined:"):
                    metadata["date"] = line.split(":", 1)[1].strip()

            return {"content": content, "metadata": metadata}

        except Exception as e:
            logger.error(f"Error parsing DOCX transcript {file_path}: {e}")
            return None

    def detect_transcript_format(self, file_path: Path) -> str:
        """Detect the format of a transcript file."""
        suffix = file_path.suffix.lower()
        name = file_path.name.lower()

        if suffix == ".json":
            return "zoom_json"
        elif suffix == ".txt":
            if "zoom" in name:
                return "zoom_txt"
            elif "meet" in name or "google" in name:
                return "google_meet_txt"
            else:
                return "unknown_txt"
        elif suffix == ".docx":
            return "docx"  # SW-12: now parseable
        else:
            return "unknown"

    # -------------------------------------------------------------- ingest --

    async def ingest_file(self, file_path: Path) -> Optional[Document]:
        """Ingest a single transcript file."""
        if not file_path.exists():
            return None

        if self._was_processed(file_path):
            logger.debug(f"Skipping already processed file: {file_path}")
            return None

        format_type = self.detect_transcript_format(file_path)
        if format_type in ("unknown", "unknown_txt"):
            logger.debug(f"Skipping unrecognized transcript format: {file_path}")
            return None

        logger.info(f"Processing transcript: {file_path} (format: {format_type})")

        parsed = None
        if format_type == "zoom_json":
            parsed = await asyncio.to_thread(self.parse_zoom_transcript, file_path)
        elif format_type == "zoom_txt":
            parsed = await asyncio.to_thread(self.parse_zoom_txt_transcript, file_path)
        elif format_type == "google_meet_txt":
            parsed = await asyncio.to_thread(
                self.parse_google_meet_transcript, file_path
            )
        elif format_type == "docx":
            parsed = await asyncio.to_thread(self.parse_docx_transcript, file_path)

        if not parsed or not parsed.get("content"):
            logger.warning(f"No content extracted from {file_path}")
            return None

        # Create Document object
        doc_id = f"transcript_{file_path.stem}"
        metadata = parsed.get("metadata", {})
        metadata["file_path"] = str(file_path)

        doc = Document(
            id=doc_id,
            content=parsed["content"],
            source_type=SourceType.MEETING_TRANSCRIPT,
            metadata=metadata,
            created_at=datetime.fromtimestamp(
                file_path.stat().st_mtime, tz=timezone.utc
            ),
        )

        self._mark_processed(file_path)
        logger.info(f"Successfully ingested transcript: {doc_id}")
        return doc

    async def ingest_all_transcripts(self) -> List[Document]:
        """Ingest all transcript files from the transcript folder."""
        documents: List[Document] = []

        # Find all supported transcript files
        patterns = ["*.json", "*.txt", "*.docx"]
        transcript_files: List[Path] = []

        for pattern in patterns:
            transcript_files.extend(self.transcript_folder.glob(pattern))

        logger.info(f"Found {len(transcript_files)} transcript files")

        # Process each file
        for file_path in transcript_files:
            if not self._running:
                break
            doc = await self.ingest_file(file_path)
            if doc:
                documents.append(doc)

        logger.info(f"Ingested {len(documents)} meeting transcripts")
        return documents

    async def watch_for_new_transcripts(self, callback) -> None:
        """Watch the transcript folder for new files (simple polling)."""
        logger.info("Starting transcript folder watcher...")

        while self._running:  # SW-12: honor the stop flag
            try:
                # Check for new files every 60 seconds
                await asyncio.sleep(60)
                if not self._running:
                    break

                documents = await self.ingest_all_transcripts()

                for doc in documents:
                    await callback(doc)

            except Exception as e:
                logger.error(f"Error in transcript watcher: {e}")

    def stop(self):
        """Stop the transcript ingester."""
        self._running = False
        logger.info(
            f"Transcript ingester stopped. Processed {len(self.processed_files)} files."
        )


# Global ingester instance
transcript_ingester = MeetingTranscriptIngester()
