"""Public API request/response models."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

EngineName = Literal["auto", "fastest", "fallback", "huntsman", "crawl4ai", "crawlee"]


class ScrapeRequest(BaseModel):
    url: str = Field(max_length=8192)
    engine: EngineName = "auto"
    formats: list[str] = Field(default_factory=lambda: ["markdown"], max_length=4)
    onlyMainContent: bool = True
    waitFor: int = Field(default=0, ge=0, le=120_000)
    waitSelector: str = Field(default="", max_length=2048)
    timeout: int = Field(default=30_000, ge=100, le=120_000)
    maxAge: int | None = Field(default=None, ge=0, le=604_800_000)
    cache: bool = True
    force: bool = False

    @field_validator("formats")
    @classmethod
    def only_markdown(cls, value: list[str]) -> list[str]:
        for item in value:
            if item != "markdown":
                raise ValueError(f"unsupported format {item!r}; only markdown is supported")
        return ["markdown"] or value

    @model_validator(mode="after")
    def wait_within_timeout(self) -> "ScrapeRequest":
        if self.waitFor >= self.timeout:
            raise ValueError("waitFor must be less than timeout")
        return self


class BatchRequest(BaseModel):
    urls: list[str] = Field(min_length=1, max_length=1000)
    scrapeOptions: ScrapeRequest | None = None


class CrawlRequest(BaseModel):
    url: str = Field(max_length=8192)
    limit: int = Field(default=20, ge=1, le=1000)
    maxDepth: int = Field(default=2, ge=1, le=10)
    scrapeOptions: ScrapeRequest | None = None


class ExtractRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    url: str = Field(max_length=8192)
    extractionSchema: dict[str, Any] | None = Field(default=None, alias="schema")
    instruction: str = Field(default="", max_length=4000)


class JobRef(BaseModel):
    id: str
    status: str
    status_url: str


class ErrorResponse(BaseModel):
    success: bool = False
    error: str
    engine: str | None = None
