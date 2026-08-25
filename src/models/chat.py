"""Request / response models for the chat API."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=32_000)

    @field_validator("question")
    @classmethod
    def strip_and_require_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("question must not be empty or whitespace")
        return cleaned


class ChatResponse(BaseModel):
    success: bool
    answer: str | None = None
    error: str | None = None
    request_id: str | None = None
    correlation_id: str | None = None
    execution_ms: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(exclude_none=True)


class ErrorResponse(BaseModel):
    success: bool = False
    error: str
    request_id: str | None = None
    correlation_id: str | None = None
