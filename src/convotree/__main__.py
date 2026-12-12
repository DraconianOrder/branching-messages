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


def _ask(prompt: str, check, default: str | None = None) -> str:
    while True:
        suffix = f" [{default}]" if default else ""
        value = input(f"{prompt}{suffix}: ").strip().strip('"').strip("'") or (default or "")
        problem = check(value)
        if problem is None:
            return value
        print(f"  {problem}")


def first_run_setup(path) -> None:
    """Ask three questions and write config.toml, so a first start just works."""
    import re
    from pathlib import Path

    print("\nNo config.toml yet. Three questions and you're set (you can edit the file later).\n")

    def repo_ok(v: str):
        p = Path(v).expanduser()
        if not p.is_dir():
            return f"There's no folder at {p}."
        if not (p / "nodes").is_dir():
            return f"{p} has no nodes/ folder. Is it the conversation repo?"
        return None

    def initials_ok(v: str):
        return None if re.fullmatch(r"[a-z]{2}", v) else "Two lowercase letters, as in your node ids (e.g. aa)."

    repo = _ask("Path to your copy of the conversation repo", repo_ok)
    me = _ask("Your initials", initials_ok)
    them = _ask("Your friend's initials", lambda v: initials_ok(v) or ("That's your own." if v == me else None))
    repo_toml = str(Path(repo).expanduser().resolve()).replace("\\", "/")
    path.write_text(
        "# Written by the first-run setup. See config.example.toml for every option.\n"
        f'repo_path = "{repo_toml}"\n'
        f'me = "{me}"\n'
        f'them = "{them}"\n'
        "dormant_weeks = 8\n"
        "fanout_cap = 2\n",
        encoding="utf-8",
    )
    print(f"\nSaved {path}.\n")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="convotree", description="Local app for a branching two-person conversation repo.")
    ap.add_argument("--config", help="path to config.toml (default: ./config.toml, then the app folder)")
    ap.add_argument("--port", type=int, help="port to listen on (default: from config, else 8765)")
    ap.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    ap.add_argument("--today", help=argparse.SUPPRESS)  # YYYY-MM-DD, for tests and screenshots
    ap.add_argument("--dev", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--version", action="store_true", help="print the version and exit")
    args = ap.parse_args(argv)

    from .config import APP_ROOT, ConfigError, find_config, load_config

    if args.version:
        from . import __version__

        print(__version__)
        return
    try:
        find_config(args.config)
    except ConfigError:
        if args.config is None and sys.stdin.isatty() and sys.stdout.isatty():
            first_run_setup(APP_ROOT / "config.toml")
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
    print(f"\nConversation tree app for {config.me} (with {config.them})", flush=True)
    print(f"  repo:   {config.repo_path}{'' if config.repo_path.is_dir() else '   <-- not found, check repo_path'}", flush=True)
    print(f"  open:   {url}", flush=True)
    print("  stop:   Ctrl+C\n", flush=True)
    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    uvicorn.run(create_app(config, today=today, dev=args.dev), host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
