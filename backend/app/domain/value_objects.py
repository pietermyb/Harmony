"""Domain value objects — immutable, identity-less concepts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Chunk:
    text: str
    index: int
    metadata: dict[str, Any] = field(default_factory=dict)
    heading: str = ""


@dataclass(frozen=True)
class EmbeddingVector:
    values: tuple[float, ...]
    dim: int = 1536

    def __post_init__(self) -> None:
        if len(self.values) != self.dim:
            raise ValueError(
                f"Expected {self.dim}-dim vector, got {len(self.values)}"
            )


@dataclass(frozen=True)
class SearchScore:
    document_id: str
    score: float
    rank: int
