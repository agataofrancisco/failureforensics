"""Configuração da aplicação, lida só de variáveis de ambiente (prefixo FF_).

Não lê ficheiros .env: a configuração vem do ambiente do processo.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FF_", extra="ignore")

    database_url: str = Field(default="sqlite:///./data/failureforensics.db")
    summary_mode: Literal["off", "mock"] = "off"
    semantic_map_path: str = "config/semantic_map.yaml"
    max_import_bytes: int = Field(default=5_000_000, ge=1024)

    # Autenticação demo com papéis. Os valores por omissão são só para desenvolvimento local
    # e devem ser substituídos por FF_TOKEN_* em qualquer outro ambiente.
    token_viewer: SecretStr = SecretStr("demo-viewer-token")
    token_analyst: SecretStr = SecretStr("demo-analyst-token")
    token_admin: SecretStr = SecretStr("demo-admin-token")

    def role_tokens(self) -> dict[str, str]:
        return {
            "viewer": self.token_viewer.get_secret_value(),
            "analyst": self.token_analyst.get_secret_value(),
            "admin": self.token_admin.get_secret_value(),
        }

    def uses_demo_tokens(self) -> bool:
        return self.role_tokens() == {
            "viewer": "demo-viewer-token",
            "analyst": "demo-analyst-token",
            "admin": "demo-admin-token",
        }


def get_settings() -> Settings:
    return Settings()
