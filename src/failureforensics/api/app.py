"""Fábrica da aplicação FastAPI."""

from __future__ import annotations

import logging
from collections.abc import Iterator

from fastapi import FastAPI, Request
from sqlalchemy.orm import Session

from failureforensics import __version__
from failureforensics.config import Settings, get_settings
from failureforensics.db import make_engine, make_session_factory
from failureforensics.incidents.service import hook_for
from failureforensics.semantic import load_semantic_map

log = logging.getLogger("failureforensics")


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    app = FastAPI(title="FailureForensics", version=__version__)
    engine = make_engine(cfg.database_url)
    app.state.settings = cfg
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)
    app.state.semantic_map = load_semantic_map(cfg.semantic_map_path)
    app.state.role_tokens = cfg.role_tokens()
    # Hook pós-persistência: corre as regras e cria o incidente (ver incidents/service.py).
    app.state.after_persist = hook_for(cfg)
    if cfg.uses_demo_tokens():
        log.warning("a usar API keys de demonstracao; definir FF_TOKEN_* fora de desenvolvimento")

    from failureforensics.api.routes_traces import router as traces_router

    @app.get("/health", tags=["ops"])
    def health() -> dict[str, str]:
        from sqlalchemy import text

        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ok", "version": __version__}

    from failureforensics.api.routes_incidents import router as incidents_router

    app.include_router(traces_router)
    app.include_router(incidents_router)
    return app


def get_session(request: Request) -> Iterator[Session]:
    session: Session = request.app.state.session_factory()
    try:
        yield session
    finally:
        session.close()
