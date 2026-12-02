import pytest
from sqlalchemy import select
from werkzeug.security import generate_password_hash

from dfai.conversation_manager import conversation_manager
from dfai.extensions import db
from dfai.models import Conversation, Message, User


@pytest.fixture
def second_user_client(db_app):
    """Create a second user and return an authenticated client for that user."""

    with db_app.app_context():
        user = User(
            username="second-user",
            email="second@example.com",
            password_hash=generate_password_hash("second-password"),
            is_active=True,
        )
        db.session.add(user)
        db.session.commit()
        user_id = user.id

    client = db_app.test_client()
    with client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True

    return client, user_id


@pytest.fixture
def owned_conversation(db_app, db_user_id):
    """Create a conversation and exchange belonging to the primary user."""

    with db_app.app_context():
        conversation_id = conversation_manager.create_conversation(db_user_id)
        conversation_manager.add_exchange(
            db_user_id,
            conversation_id,
            "Owner question",
            "Owner answer",
        )

    return conversation_id


def test_user_can_access_own_conversation(db_client, owned_conversation):
    response = db_client.get(f"/view_log?conversation_id={owned_conversation}")

    assert response.status_code == 200
    assert "Owner question" in response.text


def test_user_cannot_retrieve_another_users_conversation(
    second_user_client,
    owned_conversation,
):
    client, _user_id = second_user_client

    response = client.get(f"/view_log?conversation_id={owned_conversation}")

    assert response.status_code == 404
    assert response.json == {"error": "Conversation not found"}


def test_user_cannot_add_messages_to_another_users_conversation(
    second_user_client,
    owned_conversation,
    db_app,
):
    client, _user_id = second_user_client

    response = client.post(
        "/",
        json={
            "user_input": "Unauthorised message",
            "conversation_id": owned_conversation,
        },
    )

    assert response.status_code == 404

    with db_app.app_context():
        messages = db.session.scalars(
            select(Message).where(Message.conversation_id == owned_conversation)
        ).all()

    assert [message.content for message in messages] == [
        "Owner question",
        "Owner answer",
    ]


@pytest.mark.parametrize(
    "endpoint",
    ["/clear_memory", "/archive_log", "/delete_log"],
)
def test_user_cannot_modify_another_users_active_conversation(
    second_user_client,
    owned_conversation,
    endpoint,
):
    client, _user_id = second_user_client

    response = client.post(
        endpoint,
        json={"conversation_id": owned_conversation},
    )

    assert response.status_code == 404


def test_user_cannot_restore_another_users_archived_conversation(
    second_user_client,
    db_app,
    db_user_id,
):
    with db_app.app_context():
        conversation_id = conversation_manager.create_conversation(db_user_id)
        conversation_manager.start_new_conversation(db_user_id, conversation_id)

    client, _user_id = second_user_client
    response = client.post(
        "/unarchive_log",
        json={"conversation_id": conversation_id},
    )

    assert response.status_code == 404

    with db_app.app_context():
        conversation = db.session.get(Conversation, conversation_id)
        assert conversation.archived_at is not None


def test_archive_listing_contains_only_authenticated_users_archives(
    db_app,
    db_user_id,
    second_user_client,
):
    with db_app.app_context():
        owner_archive_id = conversation_manager.create_conversation(db_user_id)
        conversation_manager.start_new_conversation(
            db_user_id,
            owner_archive_id,
        )

        _second_client, second_user_id = second_user_client
        second_archive_id = conversation_manager.create_conversation(second_user_id)
        conversation_manager.start_new_conversation(
            second_user_id,
            second_archive_id,
        )

    second_client, _second_user_id = second_user_client
    response = second_client.get("/list_archives")

    assert response.status_code == 200
    archive_ids = {archive["id"] for archive in response.json}
    assert second_archive_id in archive_ids
    assert owner_archive_id not in archive_ids


def test_delete_other_users_conversation_does_not_delete_it(
    second_user_client,
    owned_conversation,
    db_app,
):
    client, _user_id = second_user_client
    response = client.post(
        "/delete_log",
        json={"conversation_id": owned_conversation},
    )

    assert response.status_code == 404

    with db_app.app_context():
        assert db.session.get(Conversation, owned_conversation) is not None
