"""Meeting transcript ingestion module for capturing decisions from video calls."""

import logging
from typing import List, Optional, Dict, Any
from datetime import datetime
import os
import json
from pathlib import Path

from models.decision import Document, SourceType

logger = logging.getLogger(__name__)


class MeetingTranscriptIngester:
    """Ingests meeting transcripts from Zoom/Google Meet exports."""
    
    def __init__(self, transcript_folder: str = "./transcripts"):
        self.transcript_folder = Path(transcript_folder)
        self.processed_files: set[str] = set()
        
        # Create folder if it doesn't exist
        if not self.transcript_folder.exists():
            self.transcript_folder.mkdir(parents=True, exist_ok=True)
            logger.info(f"Created transcript folder: {self.transcript_folder}")
        
        logger.info(f"Meeting transcript ingester initialized. Watching: {self.transcript_folder}")
    
    def parse_zoom_transcript(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """Parse a Zoom transcript file (JSON format)."""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # Zoom JSON transcript structure
            title = data.get('title', 'Untitled Meeting')
            meeting_id = data.get('meetingId', file_path.stem)
            participants = data.get('participants', [])
            
            # Extract chat messages and speaker content
            content_parts = [f"Meeting: {title}\nParticipants: {', '.join(participants)}\n\n"]
            
            for message in data.get('messages', []):
                speaker = message.get('speaker', 'Unknown')
                text = message.get('text', '')
                timestamp = message.get('timestamp', '')
                content_parts.append(f"[{timestamp}] {speaker}: {text}\n")
            
            content = ''.join(content_parts)
            
            return {
                'content': content,
                'metadata': {
                    'title': title,
                    'meeting_id': meeting_id,
                    'participants': participants,
                    'duration_minutes': data.get('duration', 0),
                    'date': data.get('date', ''),
                    'source_format': 'zoom_json'
                }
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
            with open(file_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            
            content = ''.join(lines)
            
            # Try to extract metadata from first few lines
            metadata = {'source_format': 'zoom_txt'}
            for line in lines[:20]:
                if line.startswith('Meeting name:'):
                    metadata['title'] = line.split(':', 1)[1].strip()
                elif line.startswith('Meeting ID:'):
                    metadata['meeting_id'] = line.split(':', 1)[1].strip()
                elif line.startswith('Date:'):
                    metadata['date'] = line.split(':', 1)[1].strip()
            
            return {
                'content': content,
                'metadata': metadata
            }
            
        except Exception as e:
            logger.error(f"Error parsing Zoom TXT transcript {file_path}: {e}")
            return None
    
    def parse_google_meet_transcript(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """Parse a Google Meet transcript file (typically TXT or DOCX)."""
        try:
            # Google Meet transcripts are usually plain text
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            metadata = {
                'source_format': 'google_meet_txt',
                'filename': file_path.name
            }
            
            # Try to extract meeting info from content
            lines = content.split('\n')[:30]
            for line in lines:
                if 'Meeting code:' in line:
                    metadata['meeting_code'] = line.split(':', 1)[1].strip()
                elif 'Joined:' in line:
                    metadata['date'] = line.split(':', 1)[1].strip()
            
            return {
                'content': content,
                'metadata': metadata
            }
            
        except Exception as e:
            logger.error(f"Error parsing Google Meet transcript {file_path}: {e}")
            return None
    
    def detect_transcript_format(self, file_path: Path) -> str:
        """Detect the format of a transcript file."""
        suffix = file_path.suffix.lower()
        name = file_path.name.lower()
        
        if suffix == '.json':
            return 'zoom_json'
        elif suffix == '.txt':
            if 'zoom' in name:
                return 'zoom_txt'
            elif 'meet' in name or 'google' in name:
                return 'google_meet_txt'
            else:
                return 'unknown_txt'
        elif suffix in ['.docx', '.doc']:
            return 'google_meet_docx'  # Would need additional library support
        else:
            return 'unknown'
    
    async def ingest_file(self, file_path: Path) -> Optional[Document]:
        """Ingest a single transcript file."""
        if file_path in self.processed_files:
            logger.debug(f"Skipping already processed file: {file_path}")
            return None
        
        format_type = self.detect_transcript_format(file_path)
        logger.info(f"Processing transcript: {file_path} (format: {format_type})")
        
        parsed = None
        if format_type == 'zoom_json':
            parsed = self.parse_zoom_transcript(file_path)
        elif format_type == 'zoom_txt':
            parsed = self.parse_zoom_txt_transcript(file_path)
        elif format_type == 'google_meet_txt':
            parsed = self.parse_google_meet_transcript(file_path)
        
        if not parsed or not parsed.get('content'):
            logger.warning(f"No content extracted from {file_path}")
            return None
        
        # Create Document object
        doc_id = f"transcript_{file_path.stem}"
        metadata = parsed.get('metadata', {})
        metadata['file_path'] = str(file_path)
        
        doc = Document(
            id=doc_id,
            content=parsed['content'],
            source_type=SourceType.MEETING_TRANSCRIPT,
            metadata=metadata,
            created_at=datetime.fromtimestamp(file_path.stat().st_mtime)
        )
        
        self.processed_files.add(file_path)
        logger.info(f"Successfully ingested transcript: {doc_id}")
        return doc
    
    async def ingest_all_transcripts(self) -> List[Document]:
        """Ingest all transcript files from the transcript folder."""
        documents = []
        
        # Find all supported transcript files
        patterns = ['*.json', '*.txt', '*.docx']
        transcript_files = []
        
        for pattern in patterns:
            transcript_files.extend(self.transcript_folder.glob(pattern))
        
        logger.info(f"Found {len(transcript_files)} transcript files")
        
        # Process each file
        for file_path in transcript_files:
            doc = await self.ingest_file(file_path)
            if doc:
                documents.append(doc)
        
        logger.info(f"Ingested {len(documents)} meeting transcripts")
        return documents
    
    async def watch_for_new_transcripts(self, callback) -> None:
        """Watch the transcript folder for new files (simple polling)."""
        import asyncio
        
        logger.info("Starting transcript folder watcher...")
        
        while True:
            try:
                # Check for new files every 60 seconds
                await asyncio.sleep(60)
                
                documents = await self.ingest_all_transcripts()
                
                for doc in documents:
                    await callback(doc)
                    
            except Exception as e:
                logger.error(f"Error in transcript watcher: {e}")
    
    def stop(self):
        """Stop the transcript ingester."""
        logger.info(f"Transcript ingester stopped. Processed {len(self.processed_files)} files.")


# Global ingester instance
transcript_ingester = MeetingTranscriptIngester()
