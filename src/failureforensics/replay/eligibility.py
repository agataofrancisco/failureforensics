"""Elegibilidade de replay: só input sintético e não redigido é reproduzível."""

from __future__ import annotations

from failureforensics.model import TraceView

REDACTION_MARK = "[REDACTED:"


def check_replayable(view: TraceView) -> tuple[bool, str]:
    """Devolve (elegível, motivo). Nunca lança excepção."""
    root = view.root()
    if root is None:
        return False, "trace sem span raiz"
    text = root.attr("replay_input")
    if not isinstance(text, str) or not text:
        return False, "sem replay_input no span raiz"
    if root.attr("replay_input.synthetic") is not True:
        return False, "replay_input não é sintético"
    if REDACTION_MARK in text:
        return False, "replay_input foi redigido"
    return True, "input sintético e íntegro"
