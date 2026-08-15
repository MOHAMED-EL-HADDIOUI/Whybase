"""Ingestors module."""

from ingestors.slack_ingestor import SlackIngester
from ingestors.docs_ingestor import GoogleDocsIngester
from ingestors.transcript_ingestor import MeetingTranscriptIngester

__all__ = ["SlackIngester", "GoogleDocsIngester", "MeetingTranscriptIngester"]
