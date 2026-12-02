# conversation_manager.py

from datetime import UTC, datetime

from sqlalchemy import select

from dfai.extensions import db
from dfai.models import Conversation, Message, User


class ConversationNotFound(Exception):
    """Raised when a conversation is unavailable to the requested user."""


class UserNotFound(Exception):
    """Raised when the configured application user is unavailable."""


class ConversationManager:
    @staticmethod
    def _utc_now():
        # Store UTC as a naive datetime for SQLite compatibility.
        return datetime.now(UTC).replace(tzinfo=None)

    @staticmethod
    def _ensure_user(user_id):
        user = db.session.get(User, user_id)

        if user is None or not user.is_active:
            raise UserNotFound(
                f"Application user {user_id} does not exist or is inactive."
            )

    @staticmethod
    def _get_owned_conversation(
        user_id,
        conversation_id,
        include_archived=False,
    ):
        statement = select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
        )

        if not include_archived:
            statement = statement.where(Conversation.archived_at.is_(None))

        conversation = db.session.scalar(statement)

        if conversation is None:
            raise ConversationNotFound("Conversation not found.")

        return conversation

    def create_conversation(self, user_id, title="New conversation"):
        self._ensure_user(user_id)

        conversation = Conversation(
            user_id=user_id,
            title=title,
        )

        try:
            db.session.add(conversation)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        return conversation.id

    def get_or_create_conversation(
        self,
        user_id,
        conversation_id=None,
    ):
        if conversation_id is None:
            return self.create_conversation(user_id)

        conversation = self._get_owned_conversation(
            user_id,
            conversation_id,
        )

        return conversation.id

    def get_history_summary(
        self,
        user_id,
        conversation_id,
        exchanges=10,
    ):
        self._get_owned_conversation(
            user_id,
            conversation_id,
        )

        # Retrieve the latest messages first, then reverse them
        # into chronological order.
        messages = db.session.scalars(
            select(Message)
            .where(
                Message.conversation_id == conversation_id,
                Message.role.in_(("user", "assistant")),
            )
            .order_by(Message.id.desc())
            .limit(exchanges * 2)
        ).all()

        messages.reverse()

        return "\n\n".join(
            f"{message.role.capitalize()}:\n{message.content}" for message in messages
        )

    def add_exchange(
        self,
        user_id,
        conversation_id,
        user_input,
        assistant_response,
    ):
        conversation = self._get_owned_conversation(
            user_id,
            conversation_id,
        )

        now = self._utc_now()

        user_message = Message(
            conversation_id=conversation_id,
            role="user",
            content=user_input,
        )

        assistant_message = Message(
            conversation_id=conversation_id,
            role="assistant",
            content=assistant_response,
        )

        conversation.updated_at = now

        try:
            db.session.add_all(
                [
                    user_message,
                    assistant_message,
                ]
            )
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

    def get_transcript(
        self,
        user_id,
        conversation_id,
    ):
        conversation = self._get_owned_conversation(
            user_id,
            conversation_id,
            include_archived=True,
        )

        messages = db.session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(
                Message.created_at.asc(),
                Message.id.asc(),
            )
        ).all()

        output = []

        for message in messages:
            timestamp = (
                message.created_at.strftime("%Y-%m-%d %H:%M:%S")
                if message.created_at
                else "Unknown timestamp"
            )

            output.append(
                f"{timestamp}\n{message.role.upper()}:\n{message.content}\n" + "-" * 40
            )

        return "\n".join(output)

    def start_new_conversation(
        self,
        user_id,
        conversation_id=None,
    ):
        """
        Start a new conversation.

        The previous conversation is archived rather than deleted,
        preserving its transcript.
        """

        now = self._utc_now()

        if conversation_id is not None:
            previous = self._get_owned_conversation(
                user_id,
                conversation_id,
            )
            previous.archived_at = now
            previous.updated_at = now

        self._ensure_user(user_id)

        new_conversation = Conversation(user_id=user_id)

        try:
            db.session.add(new_conversation)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        return new_conversation.id

    def delete_and_start_new(
        self,
        user_id,
        conversation_id=None,
    ):
        self._ensure_user(user_id)

        conversation = None

        if conversation_id is not None:
            conversation = self._get_owned_conversation(
                user_id,
                conversation_id,
                include_archived=True,
            )

        new_conversation = Conversation(user_id=user_id)

        try:
            # Insert and allocate the new ID before deleting the old row.
            db.session.add(new_conversation)
            db.session.flush()

            new_id = new_conversation.id

            # Delete the previous conversation after the new ID is allocated.
            if conversation is not None:
                db.session.delete(conversation)

            db.session.commit()

        except Exception:
            db.session.rollback()
            raise

        return new_id

    def list_archives(self, user_id):
        self._ensure_user(user_id)

        conversations = db.session.scalars(
            select(Conversation)
            .where(
                Conversation.user_id == user_id,
                Conversation.archived_at.is_not(None),
            )
            .order_by(Conversation.archived_at.desc())
        ).all()

        return [
            {
                "id": conversation.id,
                "title": conversation.title,
                "archived_at": conversation.archived_at.isoformat(
                    sep=" ",
                    timespec="seconds",
                ),
            }
            for conversation in conversations
        ]

    def restore_conversation(
        self,
        user_id,
        conversation_id,
    ):
        conversation = self._get_owned_conversation(
            user_id,
            conversation_id,
            include_archived=True,
        )

        if conversation.archived_at is None:
            raise ConversationNotFound("Conversation is not archived.")

        conversation.archived_at = None
        conversation.updated_at = self._utc_now()

        try:
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        return conversation.id


conversation_manager = ConversationManager()
