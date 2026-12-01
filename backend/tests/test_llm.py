
import json
from unittest.mock import MagicMock, patch

import httpx
import pytest

from app.services.llm import (
    ModelError,
    _chat,
    generate_sql,
    generate_answer,
)


def mock_response(status_code=200, content=None):
    response = MagicMock()
    response.status_code = status_code
    response.is_error = status_code >= 400
    response.json.return_value = content or {
        "choices": [
            {"message": {"content": "SELECT COUNT(*) FROM customers"}}
        ]
    }
    return response


def test_chat_success():
    response = mock_response()

    with patch("app.services.llm.httpx.Client") as mock_client:
        mock_client.return_value.__enter__.return_value.post.return_value = response

        result = _chat("test-key", "system", "question")

    assert result == "SELECT COUNT(*) FROM customers"


def test_chat_rejects_missing_api_key():
    with pytest.raises(ModelError, match="API key is required"):
        _chat("", "system", "question")


def test_chat_handles_invalid_api_key():
    response = mock_response(401)

    with patch("app.services.llm.httpx.Client") as mock_client:
        mock_client.return_value.__enter__.return_value.post.return_value = response

        with pytest.raises(ModelError, match="rejected the API key"):
            _chat("invalid-key", "system", "question")


def test_chat_handles_provider_server_error():
    response = mock_response(503)

    with patch("app.services.llm.httpx.Client") as mock_client:
        mock_client.return_value.__enter__.return_value.post.return_value = response

        with pytest.raises(ModelError, match="temporarily unavailable"):
            _chat("test-key", "system", "question")


def test_chat_handles_timeout():
    with patch("app.services.llm.httpx.Client") as mock_client:
        mock_client.return_value.__enter__.return_value.post.side_effect = (
            httpx.TimeoutException("timeout")
        )

        with pytest.raises(ModelError, match="timed out"):
            _chat("test-key", "system", "question")


def test_chat_handles_invalid_json_response():
    response = MagicMock()
    response.status_code = 200
    response.is_error = False
    response.json.side_effect = ValueError("invalid JSON")

    with patch("app.services.llm.httpx.Client") as mock_client:
        mock_client.return_value.__enter__.return_value.post.return_value = response

        with pytest.raises(ModelError, match="unreadable response"):
            _chat("test-key", "system", "question")


def test_generate_sql_removes_markdown_fences():
    with patch(
        "app.services.llm._chat",
        return_value="```sql\nSELECT COUNT(*) FROM customers\n```",
    ):
        result = generate_sql("How many customers?", "test-key")

    assert result == "SELECT COUNT(*) FROM customers"


def test_generate_answer_parses_valid_json():
    response = {
        "answer": "Refunds take 7 business days.",
        "missing": [],
    }

    with patch(
        "app.services.llm._chat",
        return_value=json.dumps(response),
    ):
        result = generate_answer(
            "How long do refunds take?",
            "documents",
            [],
            [{"document": "refund-policy.txt",
              "excerpt": "Refunds are processed within 7 business days."}],
            "test-key",
        )

    assert result["answer"] == "Refunds take 7 business days."
    assert result["missing"] == []


def test_generate_answer_rejects_invalid_json():
    with patch(
        "app.services.llm._chat",
        return_value="This is not JSON",
    ):
        with pytest.raises(ModelError, match="invalid answer format"):
            generate_answer(
                "What is the refund policy?",
                "documents",
                [],
                [{"document": "refund-policy.txt",
                  "excerpt": "Refunds take 7 days."}],
                "test-key",
            )


def test_generate_answer_without_evidence_skips_llm():
    with patch("app.services.llm._chat") as mock_chat:
        result = generate_answer(
            "What is the refund fee?",
            "documents",
            [],
            [],
            "test-key",
        )

    mock_chat.assert_not_called()
    assert result["missing"]
    assert "cannot answer" in result["answer"]
