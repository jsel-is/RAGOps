"""Evaluation runner CLI."""

import argparse
import json
import sys
from pathlib import Path

from app.config import get_settings
from app.evaluation.dataset import load_evaluation_dataset
from app.evaluation.report import build_evaluation_report, format_text_report
from app.retrieval.retriever import Retriever


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run RAGOps retrieval evaluation")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=Path("evaluation_data/questions.json"),
        help="Path to evaluation dataset JSON",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=None,
        help="Optional path to write JSON evaluation report",
    )
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    settings = get_settings()
    questions = load_evaluation_dataset(args.dataset)
    retriever = Retriever(settings=settings)

    results_per_question = [
        retriever.retrieve(query=question.question, top_k=settings.retrieval_top_k)
        for question in questions
    ]

    report = build_evaluation_report(settings, questions, results_per_question)
    print(format_text_report(report))

    if args.output_json is not None:
        args.output_json.write_text(json.dumps(report, indent=2), encoding="utf-8")

    return 0 if report["overall_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
