"""Tests for ingestors/transcript_ingestor.py — parsing + idempotent ingest."""

import json

import pytest

from ingestors.transcript_ingestor import MeetingTranscriptIngester
from models.decision import Document, SourceType


@pytest.fixture
def ingester(tmp_path):
    folder = tmp_path / "transcripts"
    return MeetingTranscriptIngester(transcript_folder=str(folder))


@pytest.fixture
def zoom_json_file(tmp_path):
    path = tmp_path / "team_zoom_meeting.json"
    payload = {
        "title": "Quarterly Planning",
        "meetingId": "123456789",
        "participants": ["Alice", "Bob"],
        "duration": 45,
        "date": "2024-05-01",
        "messages": [
            {"speaker": "Alice", "text": "We should use Postgres.", "timestamp": "00:00:05"},
            {"speaker": "Bob", "text": "Agreed.", "timestamp": "00:00:12"},
        ],
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


class TestDetectTranscriptFormat:
    def test_json_is_zoom(self, ingester, tmp_path):
        p = tmp_path / "whatever.json"
        p.write_text("{}", encoding="utf-8")
        assert ingester.detect_transcript_format(p) == "zoom_json"

    def test_txt_with_zoom_in_name(self, ingester, tmp_path):
        p = tmp_path / "zoom_meeting.txt"
        p.write_text("x", encoding="utf-8")
        assert ingester.detect_transcript_format(p) == "zoom_txt"

    def test_txt_with_meet_in_name(self, ingester, tmp_path):
        p = tmp_path / "google_meet_notes.txt"
        p.write_text("x", encoding="utf-8")
        assert ingester.detect_transcript_format(p) == "google_meet_txt"

    def test_txt_unknown(self, ingester, tmp_path):
        p = tmp_path / "random.txt"
        p.write_text("x", encoding="utf-8")
        assert ingester.detect_transcript_format(p) == "unknown_txt"

    def test_docx(self, ingester, tmp_path):
        p = tmp_path / "notes.docx"
        p.write_bytes(b"not really docx")
        assert ingester.detect_transcript_format(p) == "docx"

    def test_unknown_extension(self, ingester, tmp_path):
        p = tmp_path / "archive.zip"
        p.write_bytes(b"x")
        assert ingester.detect_transcript_format(p) == "unknown"


class TestParseZoomTranscript:
    def test_parses_json_meeting(self, ingester, zoom_json_file):
        parsed = ingester.parse_zoom_transcript(zoom_json_file)
        assert parsed is not None
        content = parsed["content"]
        metadata = parsed["metadata"]
        assert "Quarterly Planning" in content
        assert "Alice" in content
        assert "We should use Postgres." in content
        assert metadata["title"] == "Quarterly Planning"
        assert metadata["meeting_id"] == "123456789"
        assert metadata["participants"] == ["Alice", "Bob"]
        assert metadata["duration_minutes"] == 45
        assert metadata["source_format"] == "zoom_json"

    def test_missing_file_returns_none(self, ingester, tmp_path):
        assert ingester.parse_zoom_transcript(tmp_path / "nope.json") is None

    def test_corrupt_json_returns_none(self, ingester, tmp_path):
        p = tmp_path / "broken.json"
        p.write_text("{not json", encoding="utf-8")
        assert ingester.parse_zoom_transcript(p) is None


class TestParseZoomTxtTranscript:
    def test_parses_metadata_headers(self, ingester, tmp_path):
        p = tmp_path / "zoom_export.txt"
        p.write_text(
            "Meeting name: Sprint Review\n"
            "Meeting ID: 987 654\n"
            "Date: 2024-06-02\n"
            "\n"
            "00:00:01 Alice: Ship on Friday.\n"
            "00:00:09 Bob: Sounds good.\n",
            encoding="utf-8",
        )
        parsed = ingester.parse_zoom_txt_transcript(p)
        assert parsed is not None
        assert "Sprint Review" in parsed["content"]
        assert parsed["metadata"]["title"] == "Sprint Review"
        assert parsed["metadata"]["meeting_id"] == "987 654"
        assert parsed["metadata"]["source_format"] == "zoom_txt"


class TestParseGoogleMeetTranscript:
    def test_parses_meet_headers(self, ingester, tmp_path):
        p = tmp_path / "meet_transcript.txt"
        p.write_text(
            "Meeting code: abc-defg-hij\n"
            "Joined: 10:02 AM\n"
            "\n"
            "10:02:11 Alice: Let's move to weekly releases.\n",
            encoding="utf-8",
        )
        parsed = ingester.parse_google_meet_transcript(p)
        assert parsed is not None
        assert parsed["metadata"]["meeting_code"] == "abc-defg-hij"
        assert parsed["metadata"]["filename"] == "meet_transcript.txt"
        assert "weekly releases" in parsed["content"]


class TestParseDocxTranscript:
    def test_parses_real_docx(self, ingester, tmp_path):
        pytest.importorskip("docx")
        from docx import Document as DocxDocument

        p = tmp_path / "meeting.docx"
        d = DocxDocument()
        d.add_paragraph("Meeting name: Architecture Review")
        d.add_paragraph("Date: 2024-07-10")
        d.add_paragraph("Alice: We will adopt event sourcing.")
        d.save(str(p))

        parsed = ingester.parse_docx_transcript(p)
        assert parsed is not None
        assert "event sourcing" in parsed["content"]
        assert parsed["metadata"]["title"] == "Architecture Review"
        assert parsed["metadata"]["source_format"] == "docx"

    def test_corrupt_docx_returns_none(self, ingester, tmp_path):
        p = tmp_path / "broken.docx"
        p.write_bytes(b"this is not a zip archive")
        assert ingester.parse_docx_transcript(p) is None


class TestIngestFile:
    @pytest.mark.asyncio
    async def test_ingest_zoom_file(self, ingester, zoom_json_file):
        doc = await ingester.ingest_file(zoom_json_file)
        assert doc is not None
        assert isinstance(doc, Document)
        assert doc.id == "transcript_team_zoom_meeting"
        assert doc.source_type == SourceType.MEETING_TRANSCRIPT
        assert doc.metadata.get("file_path") == str(zoom_json_file)

    @pytest.mark.asyncio
    async def test_second_ingest_is_idempotent(self, ingester, zoom_json_file):
        first = await ingester.ingest_file(zoom_json_file)
        assert first is not None
        second = await ingester.ingest_file(zoom_json_file)
        assert second is None  # marker: name+mtime already processed

    @pytest.mark.asyncio
    async def test_unknown_format_returns_none(self, ingester, tmp_path):
        p = tmp_path / "notes.xyz"
        p.write_text("hi", encoding="utf-8")
        assert await ingester.ingest_file(p) is None

    @pytest.mark.asyncio
    async def test_missing_file_returns_none(self, ingester, tmp_path):
        assert await ingester.ingest_file(tmp_path / "missing.json") is None


class TestIngestAllTranscripts:
    @pytest.mark.asyncio
    async def test_discovers_supported_formats(self, ingester):
        folder = ingester.transcript_folder
        (folder / "zoom_a.json").write_text(
            json.dumps({"title": "A", "messages": []}), encoding="utf-8"
        )
        (folder / "zoom_b.txt").write_text("Meeting name: B\n00:00:01 X: y", encoding="utf-8")
        (folder / "skip.xyz").write_text("nope", encoding="utf-8")

        docs = await ingester.ingest_all_transcripts()
        ids = [d.id for d in docs]
        assert "transcript_zoom_a" in ids
        assert "transcript_zoom_b" in ids
        assert len(docs) == 2  # unsupported extension never picked up
