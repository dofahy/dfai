"""Reusable view decorators for application-level authorisation."""

from functools import wraps

from flask import abort
from flask_login import current_user, login_required


def admin_required(view):
    """Require an authenticated user with the administrator role."""

    @wraps(view)
    @login_required
    def wrapped_view(*args, **kwargs):
        if current_user.role != "admin":
            abort(403)

        return view(*args, **kwargs)

    return wrapped_view
