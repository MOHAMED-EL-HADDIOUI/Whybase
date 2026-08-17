"""Slack message ingestion module for capturing team conversations.

Fixes applied here:
- SW-11: full cursor pagination for both channel discovery and message
  history, bounded by ``config.slack_max_messages_per_channel`` (the old
  100-message single-page cap silently dropped history).
- SW-02: the per-channel ingestion watermark persists in the SQLite state
  store, so restarts no longer re-ingest the full channel history or lose
  the "last seen" timestamp.
- SW-13: timezone-aware timestamps (no deprecated ``utcnow``).
"""

import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional

from slack_sdk.web.async_client import AsyncWebClient

from config import config
from models.decision import Document, SourceType
from storage.state_store import state_store

logger = logging.getLogger(__name__)

WATERMARK_SOURCE = "slack"


class SlackIngester:
    """Ingests messages from Slack channels for decision extraction."""

    def __init__(self):
        if not config.is_slack_enabled:
            logger.warning(
                "Slack integration is not configured. "
                "Skipping Slack ingester initialization."
            )
            self.client = None
            self.channels: List[str] = []
            return

        self.client = AsyncWebClient(token=config.slack_bot_token)
        self.channels = config.slack_channels
        # Cache of channel name -> channel ID (rebuilt once per process)
        self._channel_ids: Dict[str, str] = {}

    # ------------------------------------------------------------ channels --

    async def _load_channel_index(self) -> None:
        """Build the name -> id index, paginating conversations.list."""
        if not self.client or self._channel_ids:
            return

        try:
            cursor = None
            while True:
                result = await self.client.conversations_list(
                    exclude_archived=True, limit=200, cursor=cursor
                )
                for channel in result.get("channels", []):
                    self._channel_ids[channel["name"]] = channel["id"]
                cursor = result.get("response_metadata", {}).get("next_cursor")
                if not cursor:
                    break
        except Exception as e:
            logger.error(f"Error building Slack channel index: {e}")

    async def get_channel_id(self, channel_name: str) -> Optional[str]:
        """Get the channel ID from a channel name."""
        await self._load_channel_index()
        channel_id = self._channel_ids.get(channel_name)
        if not channel_id:
            logger.warning(f"Channel {channel_name} not found")
        return channel_id

    # ------------------------------------------------------------ messages --

    async def fetch_messages(
        self,
        channel_id: str,
        oldest: Optional[float] = None,
        limit: int = 1000,
    ) -> List[dict]:
        """Fetch messages from a Slack channel with cursor pagination (SW-11)."""
        if not self.client:
            return []

        messages: List[dict] = []
        try:
            cursor = None
            while True:
                kwargs = {
                    "channel": channel_id,
                    "limit": min(limit - len(messages), 1000),
                }
                if oldest:
                    kwargs["oldest"] = oldest
                if cursor:
                    kwargs["cursor"] = cursor

                result = await self.client.conversations_history(**kwargs)
                page = result.get("messages", [])
                messages.extend(page)

                if len(messages) >= limit:
                    logger.info(
                        f"Slack fetch reached per-channel cap ({limit}) "
                        f"for channel {channel_id}"
                    )
                    break

                cursor = result.get("response_metadata", {}).get("next_cursor")
                if not result.get("has_more", False) or not cursor:
                    break

            logger.info(
                f"Fetched {len(messages)} messages from channel {channel_id}"
            )
            return messages
        except Exception as e:
            logger.error(
                f"Error fetching messages from channel {channel_id}: {e}"
            )
            return []

    # --------------------------------------------------------------- ingest --

    async def ingest_channel(self, channel_name: str) -> List[Document]:
        """Ingest all new messages from a specific channel."""
        documents: List[Document] = []

        channel_id = await self.get_channel_id(channel_name)
        if not channel_id:
            return documents

        # SW-02: durable per-channel watermark (survives restarts)
        oldest: Optional[float] = None
        saved = state_store.get_watermark(WATERMARK_SOURCE, channel_name)
        if saved:
            try:
                oldest = float(saved)
            except (TypeError, ValueError):
                oldest = None

        messages = await self.fetch_messages(
            channel_id,
            oldest=oldest,
            limit=config.slack_max_messages_per_channel,
        )

        newest_ts: Optional[float] = None
        for msg in messages:
            # Skip bot messages and system messages
            if msg.get("subtype") or msg.get("bot_id"):
                continue

            # Skip empty messages
            text = msg.get("text", "")
            if not text or len(text.strip()) < 10:
                continue

            ts = float(msg.get("ts", 0) or 0)
            if ts and (newest_ts is None or ts > newest_ts):
                newest_ts = ts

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
                    "timestamp": ts,
                },
                created_at=(
                    datetime.fromtimestamp(ts, tz=timezone.utc)
                    if ts
                    else datetime.now(timezone.utc)
                ),
            )
            documents.append(doc)

        # Advance the watermark only after a successful fetch (SW-02)
        if newest_ts is not None:
            state_store.set_watermark(
                WATERMARK_SOURCE, channel_name, str(newest_ts)
            )

        logger.info(
            f"Ingested {len(documents)} documents from channel {channel_name}"
        )
        return documents

    async def ingest_all_channels(self) -> List[Document]:
        """Ingest messages from all configured channels."""
        all_documents: List[Document] = []

        for channel in self.channels:
            channel_docs = await self.ingest_channel(channel.strip())
            all_documents.extend(channel_docs)

        logger.info(
            f"Total documents ingested from all channels: {len(all_documents)}"
        )
        return all_documents

    async def start_realtime_listening(self, callback):
        """Start listening to Slack messages in real-time.

        Requires Socket Mode (SLACK_APP_TOKEN). Not wired into the agent's
        loop — the watermark-based polling in ``ingest_all_channels`` covers
        the same channels incrementally.
        """
        logger.warning(
            "Realtime Slack listening requires socket mode configuration. "
            "This feature is currently disabled."
        )
        return

    def stop(self):
        """Stop the Slack ingester."""
        logger.info("Slack ingester stopped")
