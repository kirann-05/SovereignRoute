from collections import Counter

import pytest

from study.mmlu import GROUP_OF_SUBJECT, GROUPS, load_split, sample_items, shots_by_subject
from tests.conftest import make_items, write_parquet


def test_all_57_subjects_have_a_group():
    assert len(GROUP_OF_SUBJECT) == 57
    assert set(GROUP_OF_SUBJECT.values()) == set(GROUPS)


def test_group_spot_checks():
    assert GROUP_OF_SUBJECT["college_physics"] == "stem"
    assert GROUP_OF_SUBJECT["high_school_us_history"] == "humanities"
    assert GROUP_OF_SUBJECT["econometrics"] == "social_sciences"
    assert GROUP_OF_SUBJECT["professional_accounting"] == "other"
    assert GROUP_OF_SUBJECT["electrical_engineering"] == "stem"
    assert GROUP_OF_SUBJECT["clinical_knowledge"] == "other"


def test_loader_reads_ids_gold_and_groups(mmlu_dir):
    items = load_split(mmlu_dir, "test")
    assert len(items) == 60
    assert items[0].item_id == "mmlu/test/00000" and items[0].gold == "A" and items[1].gold == "B"
    assert {it.group for it in items} == {"stem", "humanities", "social_sciences"}
    assert load_split(mmlu_dir, "dev")[0].item_id == "mmlu/dev/00000"


def test_loader_rejects_unknown_subjects_and_missing_files(tmp_path):
    bad = make_items(3)
    bad[1] = bad[1].model_copy(update={"subject": "underwater_basket_weaving"})
    write_parquet(tmp_path, "test", bad)
    with pytest.raises(KeyError, match="underwater_basket_weaving"):
        load_split(tmp_path, "test")
    with pytest.raises(FileNotFoundError):
        load_split(tmp_path, "dev")


def test_sample_is_deterministic_grouped_and_seed_dependent():
    items = make_items(90)
    a, b = sample_items(items, 30, seed=1), sample_items(items, 30, seed=1)
    assert [i.item_id for i in a] == [i.item_id for i in b]
    assert [i.subject for i in a] == sorted(i.subject for i in a)           # grouped, for prefix-cache reuse
    assert {i.item_id for i in a} != {i.item_id for i in sample_items(items, 30, seed=2)}


def test_sample_is_nested_so_a_pilot_is_never_wasted():
    items = make_items(90)
    small = {i.item_id for i in sample_items(items, 15, seed=0)}
    large = {i.item_id for i in sample_items(items, 45, seed=0)}
    assert small < large and len(small) == 15 and len(large) == 45


def test_sample_is_close_to_proportional_by_subject():
    items = make_items(60, subjects=("college_physics",)) + make_items(20, subjects=("econometrics",))
    items = [it.model_copy(update={"item_id": f"mmlu/test/{i:05d}"}) for i, it in enumerate(items)]
    counts = Counter(i.subject for i in sample_items(items, 40, seed=3))
    assert abs(counts["college_physics"] - 30) <= 1 and abs(counts["econometrics"] - 10) <= 1


def test_sample_larger_than_the_data_returns_everything():
    items = make_items(10)
    assert len(sample_items(items, 500, seed=0)) == 10


def test_shots_are_the_first_k_dev_items_of_each_subject(mmlu_dir):
    shots = shots_by_subject(load_split(mmlu_dir, "dev"), k=3)
    assert set(shots) == {"college_physics", "high_school_us_history", "econometrics"}
    assert all(len(v) == 3 for v in shots.values())
    assert [s.item_id for s in shots["college_physics"]] == ["mmlu/dev/00000", "mmlu/dev/00001", "mmlu/dev/00002"]
