"""Structured answer returned by the LLM."""

from typing import Any

from pydantic import BaseModel

MAX_ITEMS = 5


class EvidenceItem(BaseModel):
    """A fact and the label of the source it comes from."""

    fact: str
    source: str


class StructuredAnswer(BaseModel):
    """LLM output. Models write fields in order, so conclusions come after evidence.

    ``check`` is a short reasoning step that makes the model compare the question
    with the sources before answering. It is not shown to the user.
    """

    check: str
    evidence: list[EvidenceItem]
    summary: str
    likely_causes: list[str]
    next_checks: list[str]
    uncertainty: str
    answer_found: bool

    def to_text(self) -> str:
        evidence = [f"{item.fact} [{item.source}]" for item in self.evidence]
        return "\n\n".join(
            [
                f"Summary\n{self.summary}",
                f"Evidence\n{_bullets(evidence)}",
                f"Likely causes\n{_bullets(self.likely_causes)}",
                f"Recommended next checks\n{_bullets(self.next_checks)}",
                f"Uncertainty\n{self.uncertainty or 'None stated.'}",
            ]
        )


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {item}" for item in items) if items else "None stated."


def answer_schema(labels: list[str]) -> dict[str, Any]:
    """JSON schema for the LLM, allowing citations only to the retrieved ``labels``."""
    strings = {"type": "array", "items": {"type": "string"}, "maxItems": MAX_ITEMS}
    properties: dict[str, Any] = {
        "check": {"type": "string"},
        "evidence": {
            "type": "array",
            "maxItems": MAX_ITEMS,
            "items": {
                "type": "object",
                "properties": {
                    "fact": {"type": "string"},
                    "source": {"type": "string", "enum": labels},
                },
                "required": ["fact", "source"],
            },
        },
        "summary": {"type": "string"},
        "likely_causes": strings,
        "next_checks": strings,
        "uncertainty": {"type": "string"},
        "answer_found": {"type": "boolean"},
    }
    return {"type": "object", "properties": properties, "required": list(properties)}
