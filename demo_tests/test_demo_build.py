from __future__ import annotations

import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from build_demo import build_site  # noqa: E402


def test_build_creates_static_pages_and_assets(tmp_path: Path) -> None:
    output = build_site(tmp_path / "site")

    assert (output / "index.html").is_file()
    assert (output / "admin-users.html").is_file()
    assert (output / "admin-settings.html").is_file()
    assert (output / "assets/css/app.css").is_file()
    assert (output / "assets/css/base.css").is_file()
    assert (output / "assets/css/workspace.css").is_file()
    assert (output / "assets/css/admin.css").is_file()
    assert (output / "assets/css/theme.css").is_file()
    assert (output / "assets/css/responsive.css").is_file()
    assert (output / "assets/css/auth.css").is_file()
    assert (output / "assets/js/app.js").is_file()
    assert (output / "assets/js/history.js").is_file()
    assert (output / "assets/js/theme.js").is_file()
    assert (output / "assets/js/providers/demo-provider.js").is_file()
    assert (output / "assets/data/responses.json").is_file()
    assert (output / "assets/data/demo-data.json").is_file()
    assert not (output / "assets/js/providers/flask-provider.js").exists()


def test_static_pages_use_relative_paths_and_demonstration_banner(
    tmp_path: Path,
) -> None:
    output = build_site(tmp_path / "site")
    for page_name in ("index.html", "admin-users.html", "admin-settings.html"):
        page = (output / page_name).read_text(encoding="utf-8")
        assert "dfai — DEMONSTRATION MODE" in page
        assert "Download dfai for full functionality" in page
        assert "assets/css/app.css" in page
        if page_name == "index.html":
            assert 'data-provider="demo"' in page
        assert "https://github.com/dofahy/dfai/releases" in page

    index = (output / "index.html").read_text(encoding="utf-8")
    assert 'href="admin-users.html"' in index
    assert 'src="assets/js/app.js"' in index


def test_demo_bundle_has_no_backend_api_dependencies(tmp_path: Path) -> None:
    output = build_site(tmp_path / "site")
    bundled_text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in output.rglob("*")
        if path.is_file() and path.suffix in {".html", ".js", ".json"}
    )

    forbidden = (
        "/clear_memory",
        "/view_log",
        "/archive_log",
        "/delete_log",
        "/list_archives",
        "/unarchive_log",
        "SQLALCHEMY_DATABASE_URI",
        "SECRET_KEY",
    )
    for value in forbidden:
        assert value not in bundled_text

    demo_provider = (output / "assets/js/providers/demo-provider.js").read_text(
        encoding="utf-8"
    )
    assert "fetch(" in demo_provider
    assert "localStorage" in demo_provider


def test_admin_preview_mutations_are_disabled(tmp_path: Path) -> None:
    output = build_site(tmp_path / "site")
    for page_name in ("admin-users.html", "admin-settings.html"):
        page = (output / page_name).read_text(encoding="utf-8")
        assert 'data-tooltip="Disabled in demo mode"' in page
        assert re.search(r"<fieldset disabled>", page)
        assert "data-demo-form" in page
        assert 'method="post"' not in page
        assert 'action="/' not in page

    settings = (output / "admin-settings.html").read_text(encoding="utf-8")
    assert "Database configuration" in settings
    assert "Security settings" in settings
    assert "Provider settings" in settings

    users = (output / "admin-users.html").read_text(encoding="utf-8")
    assert "demo-admin@example.invalid" in users
    assert "analyst@example.invalid" in users
    assert "operator@example.invalid" in users
    assert "FICTIONAL DIRECTORY" in users


def test_output_contains_no_application_database_or_secret_files(
    tmp_path: Path,
) -> None:
    output = build_site(tmp_path / "site")
    forbidden_suffixes = {".sqlite", ".sqlite3", ".db", ".pem", ".key"}
    forbidden_names = {".env", "secret.key", "config.json"}

    for path in output.rglob("*"):
        if not path.is_file():
            continue
        assert path.suffix not in forbidden_suffixes
        assert path.name not in forbidden_names
