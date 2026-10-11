"""Shared fixtures: small MMLU-shaped data, built in code so no download is needed."""

from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from study.mmlu import GROUP_OF_SUBJECT
from study.records import LETTERS, McItem

SUBJECTS = ("college_physics", "high_school_us_history", "econometrics")


def make_items(n: int, subjects=SUBJECTS, split: str = "test") -> list[McItem]:
    """n items spread over the subjects, already grouped by subject (the order the collector expects)."""
    per = [n // len(subjects) + (1 if i < n % len(subjects) else 0) for i in range(len(subjects))]
    items, idx = [], 0
    for subject, count in zip(subjects, per, strict=True):
        for _ in range(count):
            items.append(
                McItem(
                    dataset="mmlu",
                    item_id=f"mmlu/{split}/{idx:05d}",
                    subject=subject,
                    group=GROUP_OF_SUBJECT[subject],
                    question=f"Question number {idx} about {subject}?",
                    choices=(f"a{idx}", f"b{idx}", f"c{idx}", f"d{idx}"),
                    gold=LETTERS[idx % 4],
                )
            )
            idx += 1
    return items


def write_parquet(directory: Path, split: str, items: list[McItem]) -> Path:
    table = pa.table(
        {
            "question": [it.question for it in items],
            "subject": [it.subject for it in items],
            "choices": [list(it.choices) for it in items],
            "answer": [LETTERS.index(it.gold) for it in items],
        }
    )
    path = directory / f"{split}-00000-of-00001.parquet"
    pq.write_table(table, path)
    return path


@pytest.fixture
def mmlu_dir(tmp_path: Path) -> Path:
    d = tmp_path / "mmlu"
    d.mkdir()
    write_parquet(d, "test", make_items(60))
    write_parquet(d, "dev", make_items(15, split="dev"))
    return d


@pytest.fixture(scope="session")
def mock_run_dir(tmp_path_factory) -> Path:
    """Collection logs from the mock engine for three configurations, 3000 items over four subjects."""
    from study.collect import collect
    from study.engines import MockEngine
    from study.mmlu import shots_by_subject

    subjects = ("college_physics", "high_school_us_history", "econometrics", "professional_accounting")
    d = tmp_path_factory.mktemp("mockrun")
    items = make_items(3000, subjects=subjects)
    shots = shots_by_subject(make_items(20, subjects=subjects, split="dev"), 5)
    for cfg in ("S_bf16", "S_4bit", "L_4bit"):
        collect(MockEngine(cfg), items, shots, config_id=cfg, run_id="t", log_path=d / f"{cfg}.jsonl", progress=lambda _: None)
    return d
