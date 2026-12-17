"""Answer evaluation CLI: does the system notice when evidence is missing?

Runs retrieval and generation for every question and checks the same
``insufficient_evidence`` flag that the /ask endpoint returns.
"""

import argparse
import asyncio
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.config import Settings, get_settings
from app.evaluation.answerability import flagged_rate
from app.evaluation.dataset import EvaluationQuestion, load_evaluation_dataset
from app.generation.ollama_client import OllamaError
from app.generation.service import GenerationService
from app.retrieval.retriever import Retriever


async def evaluate_answers(
    questions: list[EvaluationQuestion],
    retriever: Retriever,
    generation: GenerationService,
) -> dict[str, Any]:
    """Answer every question and summarize the flags. Failed calls are not scored."""
    records: list[dict[str, Any]] = []
    scored: list[EvaluationQuestion] = []
    flagged: list[bool] = []

    for index, question in enumerate(questions, start=1):
        start = time.perf_counter()
        answer: str | None = None
        insufficient: bool | None = None
        error: str | None = None
        try:
            chunks = retriever.retrieve(question.question)
            answer, insufficient = await generation.generate_answer(question.question, chunks)
            scored.append(question)
            flagged.append(insufficient)
        except OllamaError as exc:
            error = str(exc)
        seconds = round(time.perf_counter() - start, 1)
        records.append(
            {
                "question_id": question.id,
                "question": question.question,
                "answerable": question.answerable,
                "flagged": insufficient,
                "seconds": seconds,
                "error": error,
                "answer": answer,
            }
        )
        print(
            f"[{index}/{len(questions)}] {question.id} answerable={question.answerable} "
            f"flagged={insufficient} {seconds}s {error or ''}",
            file=sys.stderr,
            flush=True,
        )

    return {
        "missing_evidence_detection_rate": flagged_rate(scored, flagged, answerable=False),
        "false_alarm_rate": flagged_rate(scored, flagged, answerable=True),
        "unanswerable_scored": sum(1 for question in scored if not question.answerable),
        "answerable_scored": sum(1 for question in scored if question.answerable),
        "errors": len(questions) - len(scored),
        "per_question": records,
    }


def format_summary(report: dict[str, Any]) -> str:
    return "\n".join(
        [
            "RAGOps Answer Evaluation",
            "  Missing evidence detected (unanswerable): "
            f"{report['missing_evidence_detection_rate']:.3f} "
            f"of {report['unanswerable_scored']}",
            f"  False alarms (answerable):               {report['false_alarm_rate']:.3f} "
            f"of {report['answerable_scored']}",
            f"  Failed generations (not scored):         {report['errors']}",
        ]
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Evaluate missing-evidence detection with the configured LLM"
    )
    parser.add_argument("--dataset", type=Path, default=Path("evaluation_data/questions.json"))
    parser.add_argument("--output-json", type=Path, default=None)
    args = parser.parse_args()

    settings: Settings = get_settings()
    questions = load_evaluation_dataset(args.dataset)
    report = asyncio.run(
        evaluate_answers(questions, Retriever(settings=settings), GenerationService())
    )
    report = {
        "timestamp": datetime.now(UTC).isoformat(),
        "model": settings.ollama_model,
        "embedding_model": settings.embedding_model,
        **report,
    }
    print(format_summary(report))
    if args.output_json is not None:
        args.output_json.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
