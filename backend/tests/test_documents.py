
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app.services.documents import (
    extract_text,
    index_document,
    retrieve_chunks,
)


def test_extract_txt_file(tmp_path):
    path = tmp_path / "policy.txt"
    path.write_text("Refunds are processed within 7 business days.")

    result = extract_text(path)

    assert "7 business days" in result


def test_extract_pdf_file(tmp_path):
    path = tmp_path / "policy.pdf"
    path.touch()

    mock_reader = MagicMock()
    mock_reader.pages = [
        MagicMock(**{"extract_text.return_value": "Refund policy"}),
        MagicMock(**{"extract_text.return_value": "Seven business days"}),
    ]

    with patch(
        "app.services.documents.PdfReader",
        return_value=mock_reader,
    ):
        result = extract_text(path)

    assert "Refund policy" in result
    assert "Seven business days" in result


def test_extract_rejects_unsupported_file(tmp_path):
    path = tmp_path / "policy.docx"
    path.touch()

    with pytest.raises(ValueError, match="Only PDF and TXT"):
        extract_text(path)


def test_index_document_marks_document_ready(tmp_path):
    path = tmp_path / "policy.txt"
    path.write_text("Refunds are processed within 7 business days.")

    mock_connection = MagicMock()
    mock_cursor = (
        mock_connection.return_value
        .__enter__.return_value
        .cursor.return_value
        .__enter__.return_value
    )
    mock_cursor.rowcount = 1

    with patch(
        "app.services.documents.connection",
        mock_connection,
    ), patch(
        "app.services.documents.chunk_text",
        return_value=["Refunds are processed within 7 business days."],
    ):
        index_document("test-document-id", path)

    executed_sql = [
        call.args[0]
        for call in mock_cursor.execute.call_args_list
    ]

    assert any(
        "status='ready'" in query
        for query in executed_sql
    )
    assert any(
        "status='completed'" in query
        for query in executed_sql
    )


def test_index_document_marks_failure(tmp_path):
    path = tmp_path / "broken.txt"
    path.write_text("Invalid document")

    mock_connection = MagicMock()
    mock_cursor = (
        mock_connection.return_value
        .__enter__.return_value
        .cursor.return_value
        .__enter__.return_value
    )
    mock_cursor.rowcount = 1

    with patch(
        "app.services.documents.connection",
        mock_connection,
    ), patch(
        "app.services.documents.extract_text",
        side_effect=ValueError("No readable text"),
    ):
        with pytest.raises(ValueError, match="No readable text"):
            index_document("test-document-id", path)

    executed_sql = [
        call.args[0]
        for call in mock_cursor.execute.call_args_list
    ]

    assert any(
        "status='failed'" in query
        for query in executed_sql
    )


def test_retrieve_chunks_is_scoped_to_user():
    mock_connection = MagicMock()
    mock_cursor = (
        mock_connection.return_value
        .__enter__.return_value
        .cursor.return_value
        .__enter__.return_value
    )

    mock_cursor.fetchall.return_value = [
        (
            "refund-policy.txt",
            "Refunds are processed within 7 business days.",
            0.85,
        )
    ]

    with patch(
        "app.services.documents.connection",
        mock_connection,
    ):
        results = retrieve_chunks(
            "refund processing days",
            user_id=123,
        )

    assert len(results) == 1
    assert results[0]["document"] == "refund-policy.txt"
    assert results[0]["score"] == 0.85

    query_args = mock_cursor.execute.call_args[0][1]

    assert query_args[1] == 123
