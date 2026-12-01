"""Logs must never carry question text: questions can contain health details."""

import io
import sys
from unittest.mock import Mock, patch

import pytest
from fastapi.testclient import TestClient
from loguru import logger

from src import logging_setup
from src.api.main import app
from src.logging_setup import configure_logging, failure_summary

QUESTION = "I have stage 3 breast cancer and my oncologist is Dr Smith, what next?"


@pytest.fixture
def logs():
    lines = []
    sink_id = logger.add(lines.append, format="{message}", diagnose=False)
    yield lines
    logger.remove(sink_id)


def _raise_with_question_in_scope(question):
    raise ValueError(f"bad input: {question}")


def test_failure_summary_has_type_and_frames_but_no_message():
    try:
        _raise_with_question_in_scope(QUESTION)
    except ValueError as e:
        line = failure_summary("/api/v1/ask", e)
    assert "ValueError" in line
    assert "_raise_with_question_in_scope" in line
    assert "breast cancer" not in line
    assert "bad input" not in line


def test_ask_error_path_logs_the_error_type_without_the_question(logs):
    generator = Mock()
    generator.generate_answer.side_effect = RuntimeError(f"upstream echoed: {QUESTION}")
    with patch("src.api.main.get_answer_generator", return_value=generator):
        response = TestClient(app).post("/api/v1/ask", json={"question": QUESTION})

    assert response.status_code == 500
    text = "\n".join(logs)
    assert "/api/v1/ask failed: RuntimeError" in text
    assert "breast cancer" not in text
    assert "Dr Smith" not in text


def test_reranker_does_not_log_the_question(logs):
    from src.retrieval.reranker import LLMReranker

    LLMReranker(llm_client=Mock(), model="gpt-4o-mini").rerank(QUESTION, [])
    assert any("Re-ranking 0 results" in line for line in logs)
    assert all("breast cancer" not in line for line in logs)


def test_default_handler_does_not_print_local_variables_in_tracebacks():
    """loguru's default diagnose=True would print `question` from each frame."""
    buf, real_stderr = io.StringIO(), sys.stderr
    sys.stderr = buf
    logging_setup._configured = False
    try:
        configure_logging()
        try:
            _raise_with_question_in_scope(QUESTION.replace("breast cancer", "SECRET-X"))
        except ValueError:
            logger.opt(exception=True).error("boom")  # message line itself is the risk tested below
    finally:
        sys.stderr = real_stderr
        logging_setup._configured = False
        configure_logging()

    out = buf.getvalue()
    assert "boom" in out
    # The exception's own message line still appears with logger.exception,
    # which is why handlers use log_failure; here we check only the locals dump.
    assert "question = " not in out
    assert "└" not in out  # diagnose annotations
