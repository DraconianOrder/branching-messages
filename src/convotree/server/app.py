"""FastAPI app: a thin layer over the core. Binds to localhost only."""

from __future__ import annotations

import datetime as dt
import shutil
import threading
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .. import __version__
from ..config import Config
from ..core import views
from ..core.repo import RepoReader
from ..core.tree import Conversation, Settings

STATIC = Path(__file__).resolve().parent.parent / "static"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


class AppState:
    def __init__(self, config: Config, today: dt.date | None = None):
        self.config = config
        self.settings = Settings(config.me, config.them, config.dormant_weeks, config.fanout_cap)
        self.reader = RepoReader(config.repo_path, self.settings.people)
        self.today_override = today
        self._conv: Conversation | None = None
        self._key: tuple | None = None
        self._lock = threading.Lock()

    @property
    def root(self) -> Path:
        return self.config.repo_path

    def today(self) -> dt.date:
        return self.today_override or dt.date.today()

    def now(self) -> dt.datetime:
        now = dt.datetime.now()
        if self.today_override:
            now = dt.datetime.combine(self.today_override, now.time())
        return now

    def conversation(self) -> Conversation:
        snap = self.reader.snapshot()
        key = (snap.fingerprint, self.today())
        with self._lock:
            if self._key != key or self._conv is None:
                self._conv = Conversation(snap, self.settings, self.today())
                self._key = key
            return self._conv


def create_app(config: Config, today: dt.date | None = None, dev: bool = False, extra_hosts: tuple[str, ...] = ()) -> FastAPI:
    app = FastAPI(title="Conversation tree", version=__version__, docs_url="/api/docs" if dev else None, redoc_url=None)
    state = AppState(config, today)
    app.state.app_state = state
    allowed_hosts = LOCAL_HOSTS | set(extra_hosts)

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        # Refuse requests that didn't come from a page served here: a wrong
        # Host (DNS rebinding), a foreign Origin, or a write without our header.
        host = (request.headers.get("host") or "").strip()
        hostname = urlparse(f"//{host}").hostname or ""
        if hostname not in allowed_hosts:
            return JSONResponse({"detail": "only localhost may use this app"}, status_code=403)
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("origin")
            if origin and (urlparse(origin).hostname or "") not in allowed_hosts:
                return JSONResponse({"detail": "cross-origin writes are refused"}, status_code=403)
            if request.headers.get("x-convotree") != "1":
                return JSONResponse({"detail": "missing X-Convotree header"}, status_code=403)
        return await call_next(request)

    def conv() -> Conversation:
        return state.conversation()

    def need_node(c: Conversation, node_id: str) -> None:
        if node_id not in c.nodes:
            raise HTTPException(404, f"no node {node_id}")

    # ---------------------------------------------------------------- read

    @app.get("/api/meta")
    def meta():
        c = conv()
        return {
            "version": __version__,
            "me": config.me,
            "them": config.them,
            "repo_path": str(config.repo_path),
            "repo_exists": config.repo_path.is_dir(),
            "fingerprint": state.reader.snapshot().fingerprint,
            "today": state.today().isoformat(),
            "settings": {"dormant_weeks": config.dormant_weeks, "fanout_cap": config.fanout_cap},
            "tools": {"git": shutil.which("git") is not None, "qmd": shutil.which("qmd") is not None},
            "counts": {"nodes": len(c.nodes), "problems": len(c.problems)},
        }

    @app.get("/api/tree")
    def tree():
        return views.tree_payload(conv())

    @app.get("/api/home")
    def home():
        return views.home_payload(conv())

    @app.get("/api/problems")
    def problems():
        return views.problems_payload(conv())

    @app.get("/api/nodes/{node_id}")
    def node(node_id: str):
        c = conv()
        need_node(c, node_id)
        return views.node_payload(c, node_id)

    @app.get("/api/branch/{node_id}")
    def branch(node_id: str):
        c = conv()
        need_node(c, node_id)
        return views.branch_payload(c, node_id)

    # extra routers (writes, sync) attach here
    from . import routes_sync, routes_write

    routes_write.register(app, state)
    routes_sync.register(app, state)

    # -------------------------------------------------------------- static

    index = STATIC / "index.html"
    if (STATIC / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")

    @app.get("/", include_in_schema=False)
    def root():
        if index.is_file():
            return FileResponse(index, headers={"Cache-Control": "no-cache"})
        return HTMLResponse(
            "<h1>Frontend not built</h1><p>Run <code>npm install</code> and <code>npm run build</code> in <code>frontend/</code>, "
            "or use the committed build in <code>src/convotree/static/</code>.</p>",
            status_code=503,
        )

    for name in ("favicon.svg",):
        f = STATIC / name
        if f.is_file():
            app.add_api_route(f"/{name}", lambda f=f: FileResponse(f), include_in_schema=False)

    return app
