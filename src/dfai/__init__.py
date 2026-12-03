"""DFAI package entry point."""

from __future__ import annotations

import argparse


def dev() -> None:
    """Run dfai with workspace-local development storage enabled."""
    import os

    os.environ.setdefault("DFAI_ENV", "development")
    main()


def main() -> None:
    """Run the local dfai web application from the installed console script."""
    from dfai.app import create_app

    parser = argparse.ArgumentParser(description="Run the dfai web application.")
    parser.add_argument("--host", help="Bind address (default: configured DFAI_HOST).")
    parser.add_argument(
        "--port", type=int, help="TCP port (default: configured DFAI_PORT)."
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable Flask debug mode (development only).",
    )
    args = parser.parse_args()

    app = create_app()
    app.run(
        host=args.host or app.config["DFAI_HOST"],
        port=args.port if args.port is not None else app.config["DFAI_PORT"],
        debug=args.debug or app.config["DFAI_DEBUG"],
    )


__all__ = ["dev", "main"]
