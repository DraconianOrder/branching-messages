"""`uv run convotree`: start the app and open it in the browser."""

from __future__ import annotations

import argparse
import datetime as dt
import socket
import sys
import threading
import webbrowser


def _free_port(preferred: int) -> int:
    for port in [preferred, *range(preferred + 1, preferred + 20)]:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise SystemExit(f"No free port near {preferred}.")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="convotree", description="Local app for a branching two-person conversation repo.")
    ap.add_argument("--config", help="path to config.toml (default: ./config.toml, then the app folder)")
    ap.add_argument("--port", type=int, help="port to listen on (default: from config, else 8765)")
    ap.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    ap.add_argument("--today", help=argparse.SUPPRESS)  # YYYY-MM-DD, for tests and screenshots
    ap.add_argument("--dev", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)

    from .config import ConfigError, load_config

    try:
        config = load_config(args.config)
    except ConfigError as e:
        print(f"\n{e}\n", file=sys.stderr)
        raise SystemExit(1) from None

    import uvicorn

    from .server.app import create_app

    today = dt.date.fromisoformat(args.today) if args.today else None
    port = _free_port(args.port or config.port)
    url = f"http://127.0.0.1:{port}/"
    print(f"\nConversation tree app for {config.me} (with {config.them})")
    print(f"  repo:   {config.repo_path}{'' if config.repo_path.is_dir() else '   <-- not found, check repo_path'}")
    print(f"  open:   {url}")
    print("  stop:   Ctrl+C\n")
    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    uvicorn.run(create_app(config, today=today, dev=args.dev), host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
