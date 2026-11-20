"""Autenticação demo por API key com papéis (viewer < analyst < admin).

As chaves vêm de FF_TOKEN_VIEWER/ANALYST/ADMIN. Os valores por omissão são só para
desenvolvimento local; ver docs/architecture.md (secção Segurança).
"""

from __future__ import annotations

import hmac
import re

from fastapi import Depends, Header, HTTPException, Request, status

ROLE_ORDER = {"viewer": 0, "analyst": 1, "admin": 2}
_ACTOR_RE = re.compile(r"^[A-Za-z0-9 _.@\-]{1,64}$")


class Principal:
    def __init__(self, role: str, actor: str) -> None:
        self.role = role
        self.actor = actor


def resolve_role(provided: str | None, tokens: dict[str, str]) -> str | None:
    if not provided:
        return None
    for role, token in tokens.items():
        if hmac.compare_digest(provided.encode(), token.encode()):
            return role
    return None


def require_role(minimum: str):
    """Dependência FastAPI que exige um papel mínimo."""

    def dependency(
        request: Request,
        x_api_key: str | None = Header(default=None),
        x_actor: str | None = Header(default=None),
    ) -> Principal:
        tokens: dict[str, str] = request.app.state.role_tokens
        role = resolve_role(x_api_key, tokens)
        if role is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "API key em falta ou inválida")
        if ROLE_ORDER[role] < ROLE_ORDER[minimum]:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"requer papel {minimum}")
        actor = x_actor if x_actor and _ACTOR_RE.match(x_actor) else role
        return Principal(role=role, actor=actor)

    return Depends(dependency)
