"""Evaluation dataset loading and schema."""

import hashlib
import json
from pathlib import Path
from typing import Self

from pydantic import BaseModel, Field, model_validator


class EvaluationQuestion(BaseModel):
    id: str = ""
    question: str
    answerable: bool = True
    relevant_sources: list[str] = Field(default_factory=list)
    relevant_chunk_ids: list[str] = Field(default_factory=list)
    required_facts: list[str] = Field(default_factory=list)
    expected_behavior: str | None = None
    relevance: dict[str, int] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _normalize(self) -> Self:
        if not self.id:
            digest = hashlib.sha256(self.question.encode("utf-8")).hexdigest()
            self.id = digest[:12]
        if self.answerable and not self.relevant_sources and not self.relevant_chunk_ids:
            raise ValueError(
                f"Question {self.id}: answerable questions need "
                "relevant_sources or relevant_chunk_ids"
            )
        if not self.answerable and self.expected_behavior is None:
            self.expected_behavior = "insufficient_evidence"
        return self


def load_evaluation_dataset(path: Path | None = None) -> list[EvaluationQuestion]:
    dataset_path = path or Path("evaluation_data/questions.json")
    raw = json.loads(dataset_path.read_text(encoding="utf-8"))
    return [EvaluationQuestion.model_validate(item) for item in raw]
