import math

import pytest
from pydantic import ValidationError

from study.records import (
    LETTERS,
    McItem,
    McRecord,
    done_keys,
    read_records,
    repair_truncated_tail,
    write_json,
)


def record(**over) -> McRecord:
    lp = {"A": math.log(0.7), "B": math.log(0.2), "C": math.log(0.05), "D": math.log(0.03)}
    base = dict(
        run_id="r",
        config_id="S_4bit",
        dataset="mmlu",
        item_id="mmlu/test/00001",
        subject="econometrics",
        group="social_sciences",
        prompt_template_id="t",
        gold="A",
        letter_logprobs=lp,
        valid_mass=sum(math.exp(v) for v in lp.values()),
        n_query_tokens=40,
        ts="2026-10-12T00:00:00+00:00",
    )
    base.update(over)
    return McRecord(**base)


def test_roundtrip_through_json():
    r = record()
    assert McRecord.model_validate_json(r.model_dump_json()) == r


def test_gold_must_be_a_letter():
    with pytest.raises(ValidationError):
        McItem(dataset="d", item_id="1", subject="s", group="g", question="q", choices=("a", "b", "c", "d"), gold="E")


@pytest.mark.parametrize(
    "bad",
    [
        {"A": -1.0, "B": -2.0, "C": -3.0},  # missing letter
        {"A": 0.5, "B": -2.0, "C": -3.0, "D": -4.0},  # probability above 1
        {"A": float("-inf"), "B": -2.0, "C": -3.0, "D": -4.0},  # not finite
        {"A": -1.0, "B": -2.0, "C": -3.0, "D": -4.0, "E": -5.0},  # extra letter
    ],
)
def test_bad_letter_logprobs_are_rejected(bad):
    with pytest.raises(ValidationError):
        record(letter_logprobs=bad, valid_mass=0.5)


def test_valid_mass_must_match_the_logprobs():
    with pytest.raises(ValidationError, match="valid_mass"):
        record(valid_mass=0.5)


def write_lines(path, records, tail=""):
    path.write_text("".join(r.model_dump_json() + "\n" for r in records) + tail, encoding="utf-8")


def test_repair_drops_only_a_cut_off_last_line(tmp_path):
    p = tmp_path / "log.jsonl"
    rs = [record(item_id=f"mmlu/test/{i:05d}") for i in range(3)]
    write_lines(p, rs, tail='{"run_id": "r", "conf')
    dropped = repair_truncated_tail(p)
    assert dropped == len('{"run_id": "r", "conf')
    assert [r.item_id for r in read_records(p)] == [r.item_id for r in rs]


def test_repair_leaves_clean_and_empty_files_alone(tmp_path):
    p = tmp_path / "log.jsonl"
    assert repair_truncated_tail(p) == 0  # does not exist
    p.write_text("")
    assert repair_truncated_tail(p) == 0  # empty
    write_lines(p, [record()])
    before = p.read_bytes()
    assert repair_truncated_tail(p) == 0 and p.read_bytes() == before


def test_corruption_in_the_middle_is_an_error_not_something_to_skip(tmp_path):
    p = tmp_path / "log.jsonl"
    good = record().model_dump_json()
    p.write_text(f"{good}\nnot json at all\n{good}\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"log\.jsonl:2"):
        list(read_records(p))


def test_done_keys(tmp_path):
    p = tmp_path / "log.jsonl"
    assert done_keys(p) == set()
    write_lines(p, [record(item_id="a"), record(item_id="b")])
    assert done_keys(p) == {("mmlu", "a"), ("mmlu", "b")}


def test_write_json_is_atomic_and_readable(tmp_path):
    p = tmp_path / "m.json"
    write_json(p, {"b": 1, "a": [1, 2]})
    assert p.read_text().startswith("{\n") and not (tmp_path / "m.json.tmp").exists()
    assert LETTERS == ("A", "B", "C", "D")
