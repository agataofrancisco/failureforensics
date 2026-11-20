"""Ponto de entrada ASGI: `uvicorn failureforensics.api.server:app`."""

from failureforensics.api.app import create_app

app = create_app()
