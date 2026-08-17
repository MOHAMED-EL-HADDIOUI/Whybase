"""Tests for processing/llm_utils.py — JSON parsing, chunking, redaction."""

import pytest

from processing.llm_utils import chunk_text, extract_json, redact_pii, strip_code_fences


class TestStripCodeFences:
    def test_removes_json_fence(self):
        text = '```json\n{"a": 1}\n```'
        assert strip_code_fences(text) == '{"a": 1}'

    def test_removes_plain_fence(self):
        text = '```\n[1, 2]\n```'
        assert strip_code_fences(text) == "[1, 2]"

    def test_leaves_unfenced_text_alone(self):
        assert strip_code_fences('{"a": 1}') == '{"a": 1}'


class TestExtractJson:
    def test_clean_object(self):
        assert extract_json('{"a": 1}') == {"a": 1}

    def test_fenced_object(self):
        text = '```json\n{"decisions": [{"title": "x"}]}\n```'
        result = extract_json(text)
        assert result == {"decisions": [{"title": "x"}]}

    def test_prose_wrapped_object(self):
        text = 'Here is the result: {"answer": 42} hope that helps!'
        assert extract_json(text) == {"answer": 42}

    def test_nested_object_with_braces_in_strings(self):
        text = 'prefix {"a": {"b": "c } d"}, "e": 1} suffix'
        result = extract_json(text)
        assert result == {"a": {"b": "c } d"}, "e": 1}

    def test_array_extraction(self):
        text = "output: [1, 2, 3]"
        assert extract_json(text) == [1, 2, 3]

    def test_garbage_returns_none(self):
        assert extract_json("no json here at all") is None

    def test_empty_returns_none(self):
        assert extract_json("") is None
        assert extract_json(None) is None


class TestChunkText:
    def test_short_text_single_chunk(self):
        assert chunk_text("short text", chunk_chars=1000) == ["short text"]

    def test_empty_text(self):
        assert chunk_text("", chunk_chars=1000) == []
        assert chunk_text(None, chunk_chars=1000) == []

    def test_long_text_splits_on_paragraphs(self):
        text = "\n\n".join(f"Paragraph {i}. " + "word " * 50 for i in range(10))
        chunks = chunk_text(text, chunk_chars=300, overlap=0)
        assert len(chunks) > 1
        for chunk in chunks:
            assert len(chunk) <= 310  # small slack for paragraph boundary

    def test_overlap_retained(self):
        text = "\n\n".join(f"Segment {i}. " + "filler " * 40 for i in range(8))
        chunks = chunk_text(text, chunk_chars=200, overlap=50)
        assert len(chunks) > 1

    def test_oversized_paragraph_hard_split_on_sentences(self):
        text = "Sentence one here. " * 60  # one giant paragraph
        chunks = chunk_text(text, chunk_chars=200, overlap=0)
        assert len(chunks) > 1


class TestRedactPii:
    def test_email_redacted(self):
        out = redact_pii("contact alice@example.com for details")
        assert "alice@example.com" not in out
        assert "[email redacted]" in out

    def test_phone_redacted(self):
        out = redact_pii("call me at +1 (555) 123-4567 tomorrow")
        assert "555" not in out
        assert "[phone redacted]" in out

    def test_clean_text_untouched(self):
        text = "no sensitive data here"
        assert redact_pii(text) == text

    def test_empty_text(self):
        assert redact_pii("") == ""
