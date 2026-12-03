from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from jinja2 import Environment, FileSystemLoader, select_autoescape

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_ROOT = PROJECT_ROOT / "src" / "dfai" / "templates"


def _render(template_name: str, *, demo_mode: bool) -> str:
    environment = Environment(
        loader=FileSystemLoader(TEMPLATE_ROOT),
        autoescape=select_autoescape(("html", "xml")),
        trim_blocks=True,
        lstrip_blocks=True,
    )

    def url_for(endpoint: str, **values: object) -> str:
        if endpoint == "static":
            return f"/static/{values.get('filename', '')}"
        return f"/{endpoint.replace('.', '/')}/"

    environment.globals.update(
        url_for=url_for,
        get_flashed_messages=lambda **_: [],
    )
    context = {
        "demo_mode": demo_mode,
        "current_user": SimpleNamespace(id=1, username="admin", role="admin"),
        "settings": {"INFERENCE_PROVIDER": "canned"},
        "users": [
            SimpleNamespace(
                id=1,
                username="admin",
                email="admin@example.invalid",
                role="admin",
                is_active=True,
            )
        ],
        "demo_application": {
            "name": "dfai",
            "version": "2.1.1",
            "environment": "Static demonstration",
            "status": "Preview only",
        },
        "chat_output": "",
        "next_url": "/",
        "forced_change": False,
        "csrf_token": lambda: "test-csrf-token",
        "demo_releases_url": "https://github.com/dofahy/dfai/releases",
    }
    return environment.get_template(template_name).render(**context)


def test_normal_flask_templates_keep_authenticated_routes_and_csrf_fields() -> None:
    index = _render("index.html", demo_mode=False)
    users = _render("admin/users.html", demo_mode=False)
    settings = _render("admin/settings.html", demo_mode=False)
    login = _render("login.html", demo_mode=False)
    password = _render("change_password.html", demo_mode=False)

    assert 'data-provider="flask"' in index
    assert 'href="/static/css/app.css"' in index
    assert 'action="/bp/logout/"' in index
    assert 'name="csrf_token"' in index
    assert 'action="/admin/create_user/"' in users
    assert 'action="/admin/settings/"' in settings
    assert 'action="/bp/login/"' in login
    assert 'action="/bp/change_password/"' in password
    assert 'name="csrf_token"' in login
    assert 'name="csrf_token"' in password


def test_static_templates_do_not_render_login_or_backend_form_actions() -> None:
    index = _render("index.html", demo_mode=True)
    users = _render("admin/users.html", demo_mode=True)
    settings = _render("admin/settings.html", demo_mode=True)

    assert 'data-provider="demo"' in index
    assert "ADMIN PREVIEW" in index
    assert "csrf_token" not in index
    assert 'method="post"' not in users
    assert 'method="post"' not in settings
    assert "Disabled in demo mode" in users
    assert "Disabled in demo mode" in settings
