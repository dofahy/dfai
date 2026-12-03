#!/usr/bin/env python3
"""Build the static, backend-free dfai public demonstration."""

from __future__ import annotations

import argparse
import json
import shutil
import tomllib
from pathlib import Path
from types import SimpleNamespace

from jinja2 import Environment, FileSystemLoader, select_autoescape

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = PROJECT_ROOT / "src" / "dfai"
TEMPLATE_ROOT = PACKAGE_ROOT / "templates"
STATIC_ROOT = PACKAGE_ROOT / "static"
DEMO_ROOT = PACKAGE_ROOT / "demo"
RELEASES_URL = "https://github.com/dofahy/dfai/releases"
PUBLIC_ASSET_SUFFIXES = {
    ".css",
    ".js",
    ".svg",
    ".ico",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
    ".avif",
    ".woff",
    ".woff2",
    ".ttf",
}


class StaticBuildError(RuntimeError):
    """Raised when the static demonstration cannot be built safely."""


def _project_version() -> str:
    with (PROJECT_ROOT / "pyproject.toml").open("rb") as handle:
        project = tomllib.load(handle)
    return str(project["project"]["version"])


def _static_url(endpoint: str, **values: object) -> str:
    if endpoint == "static":
        filename = str(values.get("filename", "")).lstrip("/")
        if not filename or ".." in Path(filename).parts:
            raise StaticBuildError(f"Invalid static asset path: {filename!r}")
        return f"assets/{filename}"

    routes = {
        "bp.index": "index.html",
        "bp.login": "index.html",
        "bp.change_password": "index.html",
        "bp.logout": "index.html",
        "admin.users": "admin-users.html",
        "admin.settings": "admin-settings.html",
    }
    try:
        return routes[endpoint]
    except KeyError as exc:
        raise StaticBuildError(
            f"Unexpected route in static template: {endpoint}"
        ) from exc


def _render_pages(output_dir: Path, demo_data: dict[str, object]) -> None:
    environment = Environment(
        loader=FileSystemLoader(TEMPLATE_ROOT),
        autoescape=select_autoescape(("html", "xml")),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    environment.globals.update(
        url_for=_static_url,
        get_flashed_messages=lambda **_: [],
    )

    current_user = SimpleNamespace(id=1, username="demo-admin", role="admin")
    context: dict[str, object] = {
        "demo_mode": True,
        "current_user": current_user,
        "settings": demo_data["settings"],
        "users": demo_data["users"],
        "demo_application": demo_data["application"],
        "chat_output": "No messages in this local demonstration conversation yet.",
        "csrf_token": lambda: "",
        "demo_releases_url": RELEASES_URL,
    }

    pages = {
        "index.html": "index.html",
        "admin-users.html": "admin/users.html",
        "admin-settings.html": "admin/settings.html",
    }
    for destination, template_name in pages.items():
        rendered = environment.get_template(template_name).render(**context)
        (output_dir / destination).write_text(rendered, encoding="utf-8")


def build_site(output_dir: Path) -> Path:
    """Render the pages and copy only public static assets and demo fixtures."""
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    demo_data = json.loads((DEMO_ROOT / "demo-data.json").read_text(encoding="utf-8"))
    demo_data["application"]["version"] = _project_version()

    # Copy only recognised browser assets. Skip symlinks and the Flask adapter:
    # the public bundle needs neither runtime data nor the server API provider.
    assets_output = output_dir / "assets"
    for source in STATIC_ROOT.rglob("*"):
        if (
            not source.is_file()
            or source.is_symlink()
            or source.suffix.lower() not in PUBLIC_ASSET_SUFFIXES
            or source.name == "flask-provider.js"
            or any(
                part.startswith(".") for part in source.relative_to(STATIC_ROOT).parts
            )
        ):
            continue
        destination = assets_output / source.relative_to(STATIC_ROOT)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)

    data_output = output_dir / "assets" / "data"
    data_output.mkdir(parents=True, exist_ok=True)
    shutil.copy2(DEMO_ROOT / "responses.json", data_output / "responses.json")
    shutil.copy2(DEMO_ROOT / "demo-data.json", data_output / "demo-data.json")

    _render_pages(output_dir, demo_data)
    return output_dir


def _safe_output_path(value: str) -> Path:
    output = Path(value)
    if not output.is_absolute():
        output = PROJECT_ROOT / output
    output = output.resolve()
    try:
        relative = output.relative_to(PROJECT_ROOT)
    except ValueError as exc:
        raise StaticBuildError(
            "Output must be inside the repository's dist/ or build/ directory."
        ) from exc
    if not relative.parts or relative.parts[0] not in {"dist", "build"}:
        raise StaticBuildError(
            "Output must be inside the repository's dist/ or build/ directory."
        )
    if output == PROJECT_ROOT / "dist" or output == PROJECT_ROOT / "build":
        raise StaticBuildError("Choose a child directory, such as dist/demo.")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        default="dist/demo",
        help="Output directory (default: dist/demo).",
    )
    arguments = parser.parse_args()

    try:
        output_dir = _safe_output_path(arguments.output_dir)
        if output_dir.exists():
            shutil.rmtree(output_dir)
        build_site(output_dir)
    except (OSError, KeyError, json.JSONDecodeError, StaticBuildError) as exc:
        parser.error(str(exc))

    print(f"Static dfai demonstration built at {output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
