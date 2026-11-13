import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from study import arc


def write(root, rows):
    (root / "ARC-Challenge").mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows), root / arc.FILES["test"][0])


ROWS = [
    {
        "id": "q1",
        "question": "Which is a gas?",
        "choices": {"text": ["ice", "steam", "rock", "wood"], "label": list("ABCD")},
        "answerKey": "B",
    },
    {"id": "q2", "question": "Pick 4.", "choices": {"text": ["1", "2", "3", "4"], "label": list("1234")}, "answerKey": "4"},
    {"id": "q3", "question": "Three options.", "choices": {"text": ["a", "b", "c"], "label": list("ABC")}, "answerKey": "A"},
    {"id": "q4", "question": "Five options.", "choices": {"text": list("abcde"), "label": list("ABCDE")}, "answerKey": "E"},
]


def test_four_option_items_load_with_numeric_labels_mapped_by_position(tmp_path):
    write(tmp_path, ROWS)
    items, skipped = arc.load_arc(tmp_path, verify=False)
    assert skipped == 2 and [it.gold for it in items] == ["B", "D"]
    assert items[0].subject == "miscellaneous" and items[0].dataset == "arc_challenge" and items[0].item_id.endswith("/q1")


def test_the_pinned_checksum_is_enforced_and_a_missing_file_says_where_to_get_it(tmp_path):
    with pytest.raises(FileNotFoundError, match="ai2_arc"):
        arc.load_arc(tmp_path)
    write(tmp_path, ROWS)
    with pytest.raises(ValueError, match="checksum"):
        arc.load_arc(tmp_path)


def test_the_subject_must_be_one_the_service_knows(tmp_path):
    write(tmp_path, ROWS)
    with pytest.raises(KeyError):
        arc.load_arc(tmp_path, subject="general_science", verify=False)
