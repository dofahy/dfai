# commands.py

import click
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

from dfai.extensions import db
from dfai.models import User


def register_commands(app):

    @app.cli.command("create-user")
    def create_user():
        """Create an application user."""

        username = click.prompt("Username").strip().lower()
        email = click.prompt("Email").strip().lower()

        if not username or not email:
            raise click.ClickException("Username and email cannot be empty.")

        if len(username) > 80 or len(email) > 254:
            raise click.ClickException(
                "Username or email exceeds the permitted length."
            )

        existing_username = db.session.scalar(
            select(User.id).where(func.lower(User.username) == username)
        )

        existing_email = db.session.scalar(
            select(User.id).where(func.lower(User.email) == email)
        )

        if existing_username is not None:
            raise click.ClickException("Username already exists.")

        if existing_email is not None:
            raise click.ClickException("Email already exists.")

        password = click.prompt(
            "Password",
            hide_input=True,
            confirmation_prompt=True,
        )

        if len(password) < 12:
            raise click.ClickException("Password must contain at least 12 characters.")

        user = User(
            username=username,
            email=email,
            password_hash=generate_password_hash(password),
            is_active=True,
        )

        try:
            db.session.add(user)
            db.session.commit()
        except IntegrityError as exc:
            db.session.rollback()
            raise click.ClickException(
                "Could not create user. Check for duplicate details."
            ) from exc

        click.echo(f"User created successfully. ID: {user.id}")
        click.echo("The user can now sign in through the application login page.")

    @app.cli.command("set-user-role")
    @click.argument("username")
    @click.argument(
        "role",
        type=click.Choice(["admin", "user"], case_sensitive=False),
    )
    def set_user_role(username, role):
        """Set an existing user's role (admin or user)."""

        username = username.strip().lower()
        role = role.lower()

        user = db.session.scalar(
            select(User).where(func.lower(User.username) == username)
        )

        if user is None:
            raise click.ClickException("User not found.")

        if user.role == "admin" and user.is_active and role != "admin":
            active_admin_count = db.session.scalar(
                select(func.count(User.id)).where(
                    User.role == "admin",
                    User.is_active.is_(True),
                )
            )
            if active_admin_count <= 1:
                raise click.ClickException(
                    "Cannot demote the last active administrator."
                )

        user.role = role

        try:
            db.session.commit()
        except IntegrityError as exc:
            db.session.rollback()
            raise click.ClickException("Could not update the user's role.") from exc

        click.echo(f"Updated {user.username} role to {user.role}.")
