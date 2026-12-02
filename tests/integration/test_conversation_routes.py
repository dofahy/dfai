import pytest
from sqlalchemy import select

from dfai.conversation_manager import conversation_manager
from dfai.extensions import db
from dfai.models import Conversation, Message


@pytest.fixture
def conversation_id(db_app, db_user_id):
    """Create a conversation with an existing exchange."""

    with db_app.app_context():
        conversation_id = conversation_manager.create_conversation(db_user_id)

        conversation_manager.add_exchange(
            db_user_id,
            conversation_id,
            "Test question",
            "Test answer",
        )

        return conversation_id


def test_view_log(db_client, conversation_id):
    """Viewing a conversation should return its transcript."""

    response = db_client.get(f"/view_log?conversation_id={conversation_id}")

    assert response.status_code == 200
    assert "Test question" in response.text
    assert "Test answer" in response.text


def test_view_log_requires_conversation_id(db_client):
    """Viewing a log without an ID should return HTTP 400."""

    response = db_client.get("/view_log")

    assert response.status_code == 400
    assert response.json == {"error": "Conversation ID is required."}


@pytest.mark.parametrize(
    "conversation_id",
    ["abc", "0", "-1"],
)
def test_view_log_invalid_conversation_id(
    db_client,
    conversation_id,
):
    """Invalid conversation IDs should be rejected."""

    response = db_client.get(f"/view_log?conversation_id={conversation_id}")

    assert response.status_code == 400


def test_view_log_missing_conversation(db_client):
    """An unknown conversation should return HTTP 404."""

    response = db_client.get("/view_log?conversation_id=9999")

    assert response.status_code == 404
    assert response.json == {"error": "Conversation not found"}


def test_clear_memory_archives_current_conversation(
    db_client,
    db_app,
    conversation_id,
):
    """Clearing memory should archive the old conversation."""

    response = db_client.post(
        "/clear_memory",
        json={"conversation_id": conversation_id},
    )

    assert response.status_code == 200

    new_id = response.json["conversation_id"]

    assert new_id != conversation_id

    with db_app.app_context():
        previous = db.session.get(Conversation, conversation_id)
        new = db.session.get(Conversation, new_id)

        assert previous.archived_at is not None
        assert new.archived_at is None


def test_clear_memory_without_id_creates_conversation(
    db_client,
    db_app,
    db_user_id,
):
    """Clearing memory without an ID should create a fresh conversation."""

    response = db_client.post("/clear_memory", json={})

    assert response.status_code == 200

    new_id = response.json["conversation_id"]

    with db_app.app_context():
        conversation = db.session.get(Conversation, new_id)

        assert conversation is not None
        assert conversation.user_id == db_user_id


def test_clear_memory_missing_conversation(
    db_client,
):
    """An unknown conversation cannot be archived through clear memory."""

    response = db_client.post(
        "/clear_memory",
        json={"conversation_id": 9999},
    )

    assert response.status_code == 404


def test_archive_log_requires_conversation_id(db_client):
    """Archiving without an ID should return HTTP 400."""

    response = db_client.post("/archive_log", json={})

    assert response.status_code == 400
    assert response.json == {"error": "Conversation ID is required."}


def test_archive_log(db_client, db_app, conversation_id):
    """Archiving should preserve the transcript and create a new chat."""

    response = db_client.post(
        "/archive_log",
        json={"conversation_id": conversation_id},
    )

    assert response.status_code == 200

    new_id = response.json["conversation_id"]

    assert new_id != conversation_id

    with db_app.app_context():
        archived = db.session.get(Conversation, conversation_id)

        assert archived.archived_at is not None

        messages = db.session.scalars(
            select(Message).where(Message.conversation_id == conversation_id)
        ).all()

        assert len(messages) == 2


def test_list_archives(db_client, conversation_id):
    """The archive endpoint should return archived conversations."""

    response = db_client.post(
        "/archive_log",
        json={"conversation_id": conversation_id},
    )

    assert response.status_code == 200

    response = db_client.get("/list_archives")

    assert response.status_code == 200

    archives = response.json

    assert len(archives) == 1
    assert archives[0]["id"] == conversation_id
    assert archives[0]["title"] == "New conversation"
    assert "archived_at" in archives[0]


def test_delete_log_requires_conversation_id(db_client):
    """Deleting without an ID should return HTTP 400."""

    response = db_client.post("/delete_log", json={})

    assert response.status_code == 400


def test_delete_log(db_client, db_app, conversation_id):
    """Deleting should remove the conversation and its messages."""

    response = db_client.post(
        "/delete_log",
        json={"conversation_id": conversation_id},
    )

    assert response.status_code == 200
    assert response.json["message"] == ("Conversation deleted successfully.")

    new_id = response.json["conversation_id"]

    assert new_id != conversation_id

    with db_app.app_context():
        assert (
            db.session.get(
                Conversation,
                conversation_id,
            )
            is None
        )

        remaining_messages = db.session.scalars(
            select(Message).where(Message.conversation_id == conversation_id)
        ).all()

        assert remaining_messages == []

        assert db.session.get(Conversation, new_id) is not None


def test_delete_log_missing_conversation(db_client):
    """An unknown conversation cannot be deleted."""

    response = db_client.post(
        "/delete_log",
        json={"conversation_id": 9999},
    )

    assert response.status_code == 404


def test_unarchive_log(
    db_client,
    db_app,
    db_user_id,
):
    """An archived conversation should be restorable."""

    with db_app.app_context():
        conversation_id = conversation_manager.create_conversation(db_user_id)

        conversation_manager.add_exchange(
            db_user_id,
            conversation_id,
            "Archived question",
            "Archived answer",
        )

        conversation_manager.start_new_conversation(
            db_user_id,
            conversation_id,
        )

    response = db_client.post(
        "/unarchive_log",
        json={"conversation_id": conversation_id},
    )

    assert response.status_code == 200
    assert response.json["conversation_id"] == conversation_id

    with db_app.app_context():
        conversation = db.session.get(
            Conversation,
            conversation_id,
        )

        assert conversation.archived_at is None


def test_unarchive_log_requires_conversation_id(db_client):
    """Restoring without an ID should return HTTP 400."""

    response = db_client.post("/unarchive_log", json={})

    assert response.status_code == 400


def test_unarchive_log_non_archived_conversation(
    db_client,
    conversation_id,
):
    """An active conversation cannot be restored."""

    response = db_client.post(
        "/unarchive_log",
        json={"conversation_id": conversation_id},
    )

    assert response.status_code == 404


def test_routes_require_authentication(db_anon_client):
    """Database routes should reject unauthenticated requests."""

    response = db_anon_client.get("/list_archives")

    assert response.status_code == 401
    assert response.json == {"error": "Authentication required."}
