"""Motor de regras versionado e catálogo de 10 tipos de falha."""

from failureforensics.rules.base import RULESET_VERSION, Finding
from failureforensics.rules.engine import evaluate, primary

__all__ = ["RULESET_VERSION", "Finding", "evaluate", "primary"]
