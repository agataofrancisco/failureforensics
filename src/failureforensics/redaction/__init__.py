"""Redacção de segredos e PII aplicada antes de qualquer escrita."""

from failureforensics.redaction.policy import redact_attributes, redact_text

__all__ = ["redact_attributes", "redact_text"]
