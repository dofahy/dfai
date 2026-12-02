from datetime import datetime

import pytest
from sqlalchemy import select

from dfai.conversation_manager import (
    ConversationManager,
    ConversationNotFound,
    UserNotFound,
)
from dfai.extensions import db
from dfai.models import Conversation, Message, User


@pytest.fixture
def manager():
    return ConversationManager()


def test_create_conversation(manager, db_app, db_user_id):
    """A conversation should be created and associated with its user."""

    with db_app.app_context():
        conversation_id = manager.create_conversation(db_user_id)

        conversation = db.session.get(Conversation, conversation_id)

        assert conversation is not None
        assert conversation.user_id == db_user_id
        assert conversation.title == "New conversation"
        assert conversation.archived_at is None


def test_create_conversation_custom_title(manager, db_app, db_user_id):
    """A custom conversation title should be retained."""

    with db_app.app_context():
        conversation_id = manager.create_conversation(
            db_user_id,
            title="Test conversation",
        )

        conversation = db.session.get(Conversation, conversation_id)

        assert conversation.title == "Test conversation"


def test_create_conversation_rejects_missing_user(manager, db_app):
    """Creating a conversation for an unknown user should fail."""

    with db_app.app_context():
        with pytest.raises(UserNotFound):
            manager.create_conversation(9999)


def test_create_conversation_rejects_inactive_user(
    manager,
    db_app,
):
    """Inactive users cannot create conversations."""

    with db_app.app_context():
        inactive_user = User(
            username="inactive",
            email="inactive@example.com",
            password_hash="test-hash",
            is_active=False,
        )

        db.session.add(inactive_user)
        db.session.commit()

        with pytest.raises(UserNotFound):
            manager.create_conversation(inactive_user.id)


def test_get_or_create_creates_conversation(
    manager,
    db_app,
    db_user_id,
):
    """A missing conversation ID should create a conversation."""

    with db_app.app_context():
        conversation_id = manager.get_or_create_conversation(db_user_id)

        assert db.session.get(Conversation, conversation_id) is not None


def test_get_or_create_reuses_existing_conversation(
    manager,
    db_app,
    db_user_id,
):
    """An existing conversation should be reused."""

    with db_app.app_context():
        conversation_id = manager.create_conversation(db_user_id)

        result = manager.get_or_create_conversation(
            db_user_id,
            conversation_id,
        )

        assert result == conversation_id

        count = db.session.scalar(select(db.func.count()).select_from(Conversation))

        assert count == 1


def test_get_or_create_rejects_missing_conversation(
    manager,
    db_app,
    db_user_id,
):
    """An unknown conversation ID should raise an exception."""

    with db_app.app_context():
        with pytest.raises(ConversationNotFound):
            manager.get_or_create_conversation(
                db_user_id,
                9999,
            )


def test_add_exchange_persists_messages(
    manager,
    db_app,
    db_user_id,
):
    """A user message and assistant response should be saved together."""

    with db_app.app_context():
        conversation_id = manager.create_conversation(db_user_id)

        manager.add_exchange(
            db_user_id,
            conversation_id,
            "Hello",
            "Hello there.",
        )

        messages = db.session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.id)
        ).all()

        assert len(messages) == 2

        assert messages[0].role == "user"
        assert messages[0].content == "Hello"

        assert messages[1].role == "assistant"
        assert messages[1].content == "Hello there."


def test_add_exchange_updates_conversation_timestamp(
    manager,
    db_app,
    db_user_id,
    monkeypatch,
):
    """Adding a message should update the conversation timestamp."""

    with db_app.app_context():
        conversation_id = manager.create_conversation(db_user_id)

        fixed_time = datetime(2030, 1, 1, 12, 0, 0)

        monkeypatch.setattr(
            manager,
            "_utc_now",
            lambda: fixed_time,
        )

        manager.add_exchange(
            db_user_id,
            conversation_id,
            "Hello",
            "Hello there.",
        )

        conversation = db.session.get(Conversation, conversation_id)

        assert conversation.updated_at == fixed_time


def test_add_exchange_rejects_missing_conversation(
    manager,
    db_app,
    db_user_id,
):
    """Messages cannot be added to a nonexistent conversation."""

    with db_app.app_context():
        with pytest.raises(ConversationNotFound):
            manager.add_exchange(
                db_user_id,
                9999,
                "Hello",
                "Response",
            )

        assert db.session.scalar(select(Message.id)) is None


def test_get_history_summary_empty(
    manager,
    db_app,
    db_user_id,
):
    """A new conversation should have an empty history summary."""

    with db_app.app_context():
        conversation_id = manager.create_conversation(db_user_id)

        result = manager.get_history_summary(
            db_user_id,
            conversation_id,
        )

        assert result == ""


def test_get_history_summary_returns_messages_in_order(
    manager,
    db_app,
    db_user_id,
):
    """Conversation history should be returned chronologically."""

    with db_app.app_context():
        conversation_id = manager.create_conversation(db_user_id)

        manager.add_exchange(
            db_user_id,
            conversation_id,
            "First question",
            "First answer",
        )

        manager.add_exchange(
            db_user_id,
            conversation_id,
            "Second question",
            "Second answer",
        )

        result = manager.get_history_summary(
            db_user_id,
            conversation_id,
        )

        assert result.index("First question") < result.index("First answer")
        assert result.index("First answer") < result.index("Second question")
        assert result.index("Second question") < result.index("Second answer")


def test_get_history_summary_limits_exchanges(
    manager,
    db_app,
    db_user_id,
):
    """Only the latest ten exchanges should be returned by default."""

    with db_app.app_context():
        conversation_id = manager.create_conversation(db_user_id)

        for number in range(11):
            manager.add_exchange(
                db_user_id,
                conversation_id,
                f"Question {number}",
                f"Answer {number}",
            )

        result = manager.get_history_summary(
            db_user_id,
            conversation_id,
        )

        assert "Question 0" not in result
        assert "Answer 0" not in result

        for number in range(1, 11):
            assert f"Question {number}" in result
            assert f"Answer {number}" in result


def test_get_history_summary_rejects_missing_conversation(
    manager,
    db_app,
    db_user_id,
):
    """History cannot be retrieved for an unknown conversation."""

    with db_app.app_context():
        with pytest.raises(ConversationNotFound):
            manager.get_history_summary(db_user_id, 9999)


def test_get_transcript(manager, db_app, db_user_id):
    """The transcript should contain timestamped messages."""

    with db_app.app_context():
        conversation_id = manager.create_conversation(db_user_id)

        manager.add_exchange(
            db_user_id,
            conversation_id,
            "Hello",
            "Hello there.",
        )

        transcript = manager.get_transcript(
            db_user_id,
            conversation_id,
        )

        assert "USER:\nHello" in transcript
        assert "ASSISTANT:\nHello there." in transcript
        assert "----------------" in transcript


def test_get_transcript_allows_archived_conversation(
    manager,
    db_app,
    db_user_id,
):
    """Archived conversations should remain readable."""

    with db_app.app_context():
        conversation_id = manager.create_conversation(db_user_id)

        manager.add_exchange(
            db_user_id,
            conversation_id,
            "Archived question",
            "Archived answer",
        )

        manager.start_new_conversation(
            db_user_id,
            conversation_id,
        )

        transcript = manager.get_transcript(
            db_user_id,
            conversation_id,
        )

        assert "Archived question" in transcript
        assert "Archived answer" in transcript


def test_get_transcript_rejects_missing_conversation(
    manager,
    db_app,
    db_user_id,
):
    """An unknown conversation should not have a transcript."""

    with db_app.app_context():
        with pytest.raises(ConversationNotFound):
            manager.get_transcript(db_user_id, 9999)


def test_start_new_conversation_archives_previous(
    manager,
    db_app,
    db_user_id,
):
    """Starting a new conversation should archive the previous one."""

    with db_app.app_context():
        previous_id = manager.create_conversation(db_user_id)

        new_id = manager.start_new_conversation(
            db_user_id,
            previous_id,
        )

        previous = db.session.get(Conversation, previous_id)
        new = db.session.get(Conversation, new_id)

        assert previous.archived_at is not None
        assert new.archived_at is None
        assert previous_id != new_id


def test_start_new_conversation_without_previous(
    manager,
    db_app,
    db_user_id,
):
    """A new conversation can be created without an existing ID."""

    with db_app.app_context():
        new_id = manager.start_new_conversation(db_user_id)

        conversation = db.session.get(Conversation, new_id)

        assert conversation is not None
        assert conversation.user_id == db_user_id
        assert conversation.archived_at is None


def test_start_new_conversation_preserves_previous_messages(
    manager,
    db_app,
    db_user_id,
):
    """Archiving must not remove previous messages."""

    with db_app.app_context():
        previous_id = manager.create_conversation(db_user_id)

        manager.add_exchange(
            db_user_id,
            previous_id,
            "Preserve this",
            "Preserved.",
        )

        manager.start_new_conversation(
            db_user_id,
            previous_id,
        )

        count = db.session.scalar(
            select(db.func.count())
            .select_from(Message)
            .where(Message.conversation_id == previous_id)
        )

        assert count == 2


def test_delete_and_start_new(
    manager,
    db_app,
    db_user_id,
):
    """Deleting should remove the old conversation and create a new one."""

    with db_app.app_context():
        previous_id = manager.create_conversation(db_user_id)

        manager.add_exchange(
            db_user_id,
            previous_id,
            "Delete this",
            "This should disappear.",
        )

        new_id = manager.delete_and_start_new(
            db_user_id,
            previous_id,
        )

        assert new_id != previous_id
        assert db.session.get(Conversation, previous_id) is None
        assert db.session.get(Conversation, new_id) is not None


def test_delete_cascades_to_messages(
    manager,
    db_app,
    db_user_id,
):
    """Deleting a conversation should delete its messages."""

    with db_app.app_context():
        conversation_id = manager.create_conversation(db_user_id)

        manager.add_exchange(
            db_user_id,
            conversation_id,
            "Delete this",
            "This should disappear.",
        )

        manager.delete_and_start_new(
            db_user_id,
            conversation_id,
        )

        messages = db.session.scalars(
            select(Message).where(Message.conversation_id == conversation_id)
        ).all()

        assert messages == []


def test_delete_and_start_new_without_id(
    manager,
    db_app,
    db_user_id,
):
    """Deletion route can create a new conversation without an ID."""

    with db_app.app_context():
        new_id = manager.delete_and_start_new(db_user_id)

        assert db.session.get(Conversation, new_id) is not None


def test_list_archives(
    manager,
    db_app,
    db_user_id,
):
    """Only archived conversations should appear in the archive list."""

    with db_app.app_context():
        first_id = manager.create_conversation(db_user_id)
        second_id = manager.create_conversation(db_user_id)

        manager.start_new_conversation(db_user_id, first_id)

        archives = manager.list_archives(db_user_id)

        assert len(archives) == 1
        assert archives[0]["id"] == first_id
        assert archives[0]["title"] == "New conversation"
        assert "archived_at" in archives[0]

        assert second_id not in [item["id"] for item in archives]


def test_list_archives_rejects_missing_user(manager, db_app):
    """Archive listing requires an existing active user."""

    with db_app.app_context():
        with pytest.raises(UserNotFound):
            manager.list_archives(9999)


def test_restore_conversation(
    manager,
    db_app,
    db_user_id,
):
    """Restoring should clear the archive timestamp."""

    with db_app.app_context():
        conversation_id = manager.create_conversation(db_user_id)

        manager.start_new_conversation(
            db_user_id,
            conversation_id,
        )

        result = manager.restore_conversation(
            db_user_id,
            conversation_id,
        )

        conversation = db.session.get(
            Conversation,
            conversation_id,
        )

        assert result == conversation_id
        assert conversation.archived_at is None


def test_restore_non_archived_conversation(
    manager,
    db_app,
    db_user_id,
):
    """Restoring an active conversation should fail."""

    with db_app.app_context():
        conversation_id = manager.create_conversation(db_user_id)

        with pytest.raises(ConversationNotFound):
            manager.restore_conversation(
                db_user_id,
                conversation_id,
            )


def test_restore_missing_conversation(
    manager,
    db_app,
    db_user_id,
):
    """Restoring an unknown conversation should fail."""

    with db_app.app_context():
        with pytest.raises(ConversationNotFound):
            manager.restore_conversation(db_user_id, 9999)
