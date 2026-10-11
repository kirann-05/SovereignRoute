"""Prompt templates. A template id names an exact text format; change the format, change the id.

MMLU five-shot, plain text with no chat template (the format lm-evaluation-harness uses). The
answer is read from the next-token distribution after the final "Answer:", so the query must end
exactly there: no trailing space or newline, because the answer token is " A" with its own space.
The same text goes to every precision of every model, which is what makes the precision-transfer
comparison fair.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence

from study.records import LETTERS, McItem, McQuestion

MMLU_TEMPLATE_ID = "mmlu_5shot_v1"


def pretty_subject(subject: str) -> str:
    return subject.replace("_", " ")


def format_question(item: McQuestion, with_answer: bool) -> str:
    lines = [item.question.strip()]
    lines += [f"{letter}. {choice}" for letter, choice in zip(LETTERS, item.choices, strict=True)]
    if with_answer:
        lines.append(f"Answer: {item.gold}")  # only a worked example (a McItem) has a gold answer
    else:
        lines.append("Answer:")
    return "\n".join(lines)


def build_prefix(subject: str, shots: Sequence[McItem]) -> str:
    """Instruction line plus the worked examples. Computed once per subject and cached."""
    header = f"The following are multiple choice questions (with answers) about {pretty_subject(subject)}.\n\n"
    return header + "".join(format_question(s, True) + "\n\n" for s in shots)


def build_query(item: McQuestion) -> str:
    return format_question(item, False)


def template_fingerprint() -> str:
    """Hash of the rendered template on a fixed dummy example. Stored in every run manifest, so a
    silent edit to the format shows up as a changed hash."""
    dummy = McItem(
        dataset="fingerprint",
        item_id="0",
        subject="some_subject",
        group="other",
        question="What is 1 + 1?",
        choices=("1", "2", "3", "4"),
        gold="B",
    )
    text = build_prefix(dummy.subject, [dummy, dummy]) + build_query(dummy)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
