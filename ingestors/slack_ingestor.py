"""Slack message ingestion module for capturing team conversations."""

import logging
from typing import List, Optional, AsyncGenerator
from datetime import datetime, timedelta
from slack_sdk.web.async_client import AsyncWebClient

from config import config
from models.decision import Document, SourceType

logger = logging.getLogger(__name__)


class SlackIngester:
    """Ingests messages from Slack channels for decision extraction."""
    
    def __init__(self):
        if not config.is_slack_enabled:
            logger.warning("Slack integration is not configured. Skipping Slack ingester initialization.")
            self.client = None
            return
        
        self.client = AsyncWebClient(token=config.slack_bot_token)
        self.channels = config.slack_channels
        self.last_ingestion_time: dict[str, datetime] = {}
        
    async def get_channel_id(self, channel_name: str) -> Optional[str]:
        """Get the channel ID from a channel name."""
        try:
            result = await self.client.conversations_list()
            for channel in result["channels"]:
                if channel["name"] == channel_name:
                    return channel["id"]
            logger.warning(f"Channel {channel_name} not found")
            return None
        except Exception as e:
            logger.error(f"Error getting channel ID for {channel_name}: {e}")
            return None
    
    async def fetch_messages(
        self, 
        channel_id: str, 
        oldest: Optional[float] = None,
        limit: int = 100
    ) -> List[dict]:
        """Fetch messages from a Slack channel."""
        try:
            kwargs = {"channel": channel_id, "limit": limit}
            if oldest:
                kwargs["oldest"] = oldest
            
            result = await self.client.conversations_history(**kwargs)
            messages = result.get("messages", [])
            logger.info(f"Fetched {len(messages)} messages from channel {channel_id}")
            return messages
        except Exception as e:
            logger.error(f"Error fetching messages from channel {channel_id}: {e}")
            return []
    
    async def ingest_channel(self, channel_name: str) -> List[Document]:
        """Ingest all new messages from a specific channel."""
        documents = []
        
        channel_id = await self.get_channel_id(channel_name)
        if not channel_id:
            return documents
        
        # Get last ingestion time for this channel
        last_ingestion = self.last_ingestion_time.get(channel_name)
        oldest = None
        if last_ingestion:
            oldest = last_ingestion.timestamp()
        
        # Fetch messages since last ingestion
        messages = await self.fetch_messages(channel_id, oldest=oldest)
        
        # Convert messages to Document objects
        for msg in messages:
            # Skip bot messages and system messages
            if msg.get("subtype") or msg.get("bot_id"):
                continue
            
            # Skip empty messages
            text = msg.get("text", "")
            if not text or len(text.strip()) < 10:
                continue
            
            # Create document
            doc_id = f"{channel_id}-{msg.get('ts', '')}"
            doc = Document(
                id=doc_id,
                content=text,
                source_type=SourceType.SLACK,
                metadata={
                    "channel": channel_name,
                    "channel_id": channel_id,
                    "user": msg.get("user"),
                    "thread_ts": msg.get("thread_ts"),
                    "timestamp": float(msg.get("ts", 0))
                },
                created_at=datetime.fromtimestamp(float(msg.get("ts", 0))) if msg.get("ts") else datetime.utcnow()
            )
            documents.append(doc)
        
        # Update last ingestion time
        if messages:
            self.last_ingestion_time[channel_name] = datetime.utcnow()
        
        logger.info(f"Ingested {len(documents)} documents from channel {channel_name}")
        return documents
    
    async def ingest_all_channels(self) -> List[Document]:
        """Ingest messages from all configured channels."""
        all_documents = []
        
        for channel in self.channels:
            channel_docs = await self.ingest_channel(channel.strip())
            all_documents.extend(channel_docs)
        
        logger.info(f"Total documents ingested from all channels: {len(all_documents)}")
        return all_documents
    
    async def start_realtime_listening(self, callback):
        """Start listening to Slack messages in real-time."""
        logger.warning("Realtime Slack listening requires socket mode configuration. This feature is currently disabled.")
        return
    
    def stop(self):
        """Stop the Slack ingester."""
        logger.info("Slack ingester stopped")
