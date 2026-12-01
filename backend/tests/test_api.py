
from unittest.mock import patch
from fastapi.testclient import TestClient

from app.main import app
from app.api.auth import current_user

client = TestClient(app)

USER_ONE = {"id": "user-one"}
USER_TWO = {"id": "user-two"}

USER_ONE_HEADERS = {
    "Authorization": "Bearer test-user-one"
}

USER_TWO_HEADERS = {
    "Authorization": "Bearer test-user-two"
}


def fake_user_one():
    return USER_ONE


def fake_user_two():
    return USER_TWO


def test_health_endpoint():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_documents_requires_authentication():
    response = client.get("/documents")

    assert response.status_code == 401


def test_invalid_user_key_is_rejected():
    with patch(
        "app.api.auth.get_user_by_key",
        return_value=None,
    ):
        response = client.get(
            "/documents",
            headers={"Authorization": "Bearer invalid-key"},
        )

    assert response.status_code == 401


def test_document_listing_is_user_scoped():
    with patch(
        "app.api.documents.connection"
    ) as mock_connection:

        mock_cursor = (
            mock_connection.return_value
            .__enter__.return_value
            .cursor.return_value
            .__enter__.return_value
        )

        mock_cursor.fetchall.return_value = []

        app.dependency_overrides[current_user] = fake_user_one

        try:
            response = client.get(
                "/documents",
                headers=USER_ONE_HEADERS,
            )
        finally:
            app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == []

    executed_query = mock_cursor.execute.call_args[0][0]

    assert "owner_user_id" in executed_query


def test_ask_requires_authentication():
    response = client.post(
        "/ask",
        json={"question": "How many customers are present?"},
    )

    assert response.status_code == 401


def test_ask_requires_model_api_key():
    app.dependency_overrides[current_user] = fake_user_one

    try:
        response = client.post(
            "/ask",
            headers=USER_ONE_HEADERS,
            json={"question": "How many customers are present?"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 400
    assert "Model API key is required" in response.json()["detail"]


def test_ask_rejects_short_question():
    app.dependency_overrides[current_user] = fake_user_one

    try:
        response = client.post(
            "/ask",
            headers={
                **USER_ONE_HEADERS,
                "X-Model-Api-Key": "test-key",
            },
            json={"question": "Hi"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422


def test_ask_rejects_missing_question():
    app.dependency_overrides[current_user] = fake_user_one

    try:
        response = client.post(
            "/ask",
            headers={
                **USER_ONE_HEADERS,
                "X-Model-Api-Key": "test-key",
            },
            json={},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422


def test_upload_rejects_unsupported_file_type():
    app.dependency_overrides[current_user] = fake_user_one
    try:
        response = client.post(
            "/documents",
            headers=USER_ONE_HEADERS,
            files={"file": ("malware.exe", b"content", "application/octet-stream")},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 415


def test_upload_rejects_empty_file():
    app.dependency_overrides[current_user] = fake_user_one
    try:
        response = client.post(
            "/documents",
            headers=USER_ONE_HEADERS,
            files={"file": ("empty.txt", b"", "text/plain")},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 400


def test_upload_rejects_oversized_file():
    with patch("app.api.documents.MAX_UPLOAD_BYTES", 10):
        app.dependency_overrides[current_user] = fake_user_one
        try:
            response = client.post(
                "/documents",
                headers=USER_ONE_HEADERS,
                files={"file": ("large.txt", b"x" * 11, "text/plain")},
            )
        finally:
            app.dependency_overrides.clear()

    assert response.status_code == 413


def test_valid_txt_upload_is_accepted(tmp_path):
    with patch("app.api.documents.connection") as mock_connection, \
         patch("app.api.documents.STORAGE_DIR", tmp_path), \
         patch("app.api.documents.index_document") as mock_index:

        mock_cursor = (
            mock_connection.return_value
            .__enter__.return_value
            .cursor.return_value
            .__enter__.return_value
        )
        mock_cursor.fetchone.return_value = None

        app.dependency_overrides[current_user] = fake_user_one
        try:
            response = client.post(
                "/documents",
                headers=USER_ONE_HEADERS,
                files={"file": ("policy.txt", b"Refunds take 7 days.", "text/plain")},
            )
        finally:
            app.dependency_overrides.clear()

    assert response.status_code == 202
    assert response.json()["status"] == "uploaded"
    assert response.json()["duplicate"] is False
    assert list(tmp_path.iterdir())
    mock_index.assert_called_once()


def test_duplicate_upload_is_detected():
    existing_id = "4821459c-774c-414a-885c-649808b0b313"

    with patch("app.api.documents.connection") as mock_connection:
        mock_cursor = (
            mock_connection.return_value
            .__enter__.return_value
            .cursor.return_value
            .__enter__.return_value
        )
        mock_cursor.fetchone.return_value = (existing_id, "ready")

        app.dependency_overrides[current_user] = fake_user_one
        try:
            response = client.post(
                "/documents",
                headers=USER_ONE_HEADERS,
                files={"file": ("policy.txt", b"Existing policy.", "text/plain")},
            )
        finally:
            app.dependency_overrides.clear()

    assert response.status_code == 202
    assert response.json()["duplicate"] is True
    assert response.json()["id"] == existing_id


def test_document_detail_is_owner_scoped():
    with patch("app.api.documents.connection") as mock_connection:
        mock_cursor = (
            mock_connection.return_value
            .__enter__.return_value
            .cursor.return_value
            .__enter__.return_value
        )
        mock_cursor.fetchone.return_value = None

        app.dependency_overrides[current_user] = fake_user_two
        try:
            response = client.get(
                "/documents/4821459c-774c-414a-885c-649808b0b313",
                headers=USER_TWO_HEADERS,
            )
        finally:
            app.dependency_overrides.clear()

    assert response.status_code == 404

    executed_query = mock_cursor.execute.call_args[0][0]
    assert "owner_user_id" in executed_query
