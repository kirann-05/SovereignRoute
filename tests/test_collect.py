import json

import numpy as np
import pytest

from study.collect import collect, main
from study.engines import MockEngine
from study.mmlu import shots_by_subject
from study.records import read_records
from study.replay.experiment import guarantee_experiment
from study.replay.rules import LearnThenTest, grid_from_pilot
from study.signals import align, derive
from tests.conftest import SUBJECTS, make_items


def shots_for(items):
    return shots_by_subject(make_items(15, split="dev"), 5)


def run(config, items, path, **kw):
    engine = MockEngine(config)
    stats = collect(engine, items, shots_for(items), config_id=config, run_id="t", log_path=path, progress=lambda _: None, **kw)
    return engine, stats


def test_one_record_per_item_and_one_prefix_per_subject(tmp_path):
    items = make_items(30)
    engine, stats = run("S_bf16", items, tmp_path / "S_bf16.jsonl")
    recs = list(read_records(tmp_path / "S_bf16.jsonl"))
    assert [r.item_id for r in recs] == [i.item_id for i in items]
    assert engine.subjects_started == list(SUBJECTS)  # prefix computed once per subject, not per question
    assert stats["items_new"] == 30 and stats["items_done_before"] == 0
    assert all(0.9 < r.valid_mass < 1.0 and r.prompt_template_id == "mmlu_5shot_v1" for r in recs)


def test_resume_extends_the_log_without_touching_what_is_there(tmp_path):
    items, path = make_items(30), tmp_path / "log.jsonl"
    run("S_4bit", items[:12], path)
    first_lines = path.read_text().splitlines()
    _, stats = run("S_4bit", items, path)
    lines = path.read_text().splitlines()
    assert stats["items_done_before"] == 12 and stats["items_new"] == 18
    assert lines[:12] == first_lines and len(lines) == 30
    assert len({r.item_id for r in read_records(path)}) == 30
    _, again = run("S_4bit", items, path)
    assert again["items_new"] == 0 and len(path.read_text().splitlines()) == 30


def test_a_run_killed_mid_write_recovers(tmp_path):
    items, path = make_items(30), tmp_path / "log.jsonl"
    run("S_4bit", items[:10], path)
    with open(path, "a") as f:
        f.write('{"run_id": "t", "config_id": "S_4b')  # the process died here
    _, stats = run("S_4bit", items, path)
    assert stats["truncated_bytes_dropped"] > 0 and stats["items_new"] == 20
    assert len(list(read_records(path))) == 30


def test_the_mock_is_deterministic_and_configs_share_item_difficulty(tmp_path):
    items = make_items(300)
    run("S_bf16", items, tmp_path / "a.jsonl")
    run("S_bf16", items, tmp_path / "a2.jsonl")
    run("S_4bit", items, tmp_path / "b.jsonl")

    # Everything but the wall-clock timestamp must match (under load two runs can straddle a second).
    def content(path):
        return [{k: v for k, v in json.loads(line).items() if k != "ts"} for line in path.read_text().splitlines()]

    assert content(tmp_path / "a.jsonl") == content(tmp_path / "a2.jsonl")
    bf16, four = derive(read_records(tmp_path / "a.jsonl")), derive(read_records(tmp_path / "b.jsonl"))
    # 4-bit can lose answers the full-precision model got right, never gain new ones
    assert not np.any(four.correct & ~bf16.correct) and four.accuracy < bf16.accuracy


def test_logs_flow_into_the_replay_code_end_to_end(tmp_path):
    """collect -> JSONL -> derive -> ItemSet -> calibrated rule -> guarantee check, all on mock data."""
    items = make_items(3000)
    for cfg in ("S_bf16", "S_4bit"):
        run(cfg, items, tmp_path / f"{cfg}.jsonl")
    bf16, four = align(*(derive(read_records(tmp_path / f"{c}.jsonl")) for c in ("S_bf16", "S_4bit")))
    assert len(bf16) == len(four) == 3000
    pilot, cal, test = (slice(0, 500), slice(500, 1500), slice(1500, 3000))
    sig = "msp"
    full = bf16.itemset(sig)
    grid = grid_from_pilot(full.score[pilot], top_acceptance=0.3)
    res = guarantee_experiment(
        LearnThenTest(grid),
        full.take(np.arange(3000)[cal]),
        full.take(np.arange(3000)[test]),
        alpha=0.35,
        delta=0.1,
        n_cal=800,
        n_draws=40,
        rng=np.random.default_rng(0),
    )
    assert res.n_draws == 40 and 0.0 <= res.gvr <= 1.0 and res.mean_acceptance > 0.0


def test_cli_writes_a_log_and_a_manifest(mmlu_dir, tmp_path):
    out = tmp_path / "runs"
    assert (
        main(
            [
                "--engine",
                "mock",
                "--config-id",
                "S_4bit",
                "--mmlu-dir",
                str(mmlu_dir),
                "--n",
                "30",
                "--run-id",
                "pilot",
                "--out-dir",
                str(out),
            ]
        )
        == 0
    )
    log, manifest = out / "pilot" / "S_4bit.jsonl", json.loads((out / "pilot" / "manifest.S_4bit.json").read_text())
    assert len(list(read_records(log))) == 30
    assert manifest["dataset"]["n_in_sample"] == 30 and len(manifest["dataset"]["test_parquet_sha256"]) == 64
    assert manifest["engine"] == {"engine": "mock", "config_id": "S_4bit"} and manifest["prompt_template_id"] == "mmlu_5shot_v1"
    assert (
        main(
            [
                "--engine",
                "mock",
                "--config-id",
                "S_4bit",
                "--mmlu-dir",
                str(mmlu_dir),
                "--n",
                "45",
                "--run-id",
                "pilot",
                "--out-dir",
                str(out),
            ]
        )
        == 0
    )  # raising --n extends the same log
    assert len(list(read_records(log))) == 45


def test_cli_requires_a_repo_for_the_real_engine(mmlu_dir, tmp_path):
    with pytest.raises(SystemExit):
        main(
            [
                "--engine",
                "mlx",
                "--config-id",
                "S_4bit",
                "--mmlu-dir",
                str(mmlu_dir),
                "--n",
                "5",
                "--run-id",
                "x",
                "--out-dir",
                str(tmp_path),
            ]
        )


def test_duty_cycle_rests_between_items(tmp_path):
    ticks = iter(i * 0.1 for i in range(10_000))  # every clock() call advances 0.1 s
    sleeps = []
    collect(
        MockEngine("S_4bit"),
        make_items(6),
        shots_for(None),
        config_id="S_4bit",
        run_id="t",
        log_path=tmp_path / "l.jsonl",
        progress=lambda _: None,
        every=10**9,
        duty=0.5,
        clock=lambda: next(ticks),
        sleep=sleeps.append,
    )
    assert len(sleeps) == 6 and all(s == pytest.approx(0.1) for s in sleeps)  # as long as each item took


def test_full_duty_never_sleeps(tmp_path):
    sleeps = []
    collect(
        MockEngine("S_4bit"),
        make_items(6),
        shots_for(None),
        config_id="S_4bit",
        run_id="t",
        log_path=tmp_path / "l.jsonl",
        progress=lambda _: None,
        sleep=sleeps.append,
    )
    assert sleeps == []


@pytest.mark.parametrize("duty", [0, -0.5, 1.5])
def test_a_nonsense_duty_is_refused(tmp_path, duty):
    with pytest.raises(ValueError, match="duty"):
        collect(
            MockEngine("S_4bit"),
            make_items(3),
            shots_for(None),
            config_id="S_4bit",
            run_id="t",
            log_path=tmp_path / "l.jsonl",
            progress=lambda _: None,
            duty=duty,
        )


def test_a_pause_file_holds_the_run_until_it_is_deleted(tmp_path):
    pause, messages, waited = tmp_path / "PAUSE", [], []
    pause.write_text("")

    def sleep(seconds):
        waited.append(seconds)
        if len(waited) == 3:  # the user deletes the file after three seconds
            pause.unlink()

    stats = collect(
        MockEngine("S_4bit"),
        make_items(5),
        shots_for(None),
        config_id="S_4bit",
        run_id="t",
        log_path=tmp_path / "l.jsonl",
        progress=messages.append,
        pause_file=pause,
        sleep=sleep,
    )
    assert waited == [1.0, 1.0, 1.0] and stats["items_new"] == 5
    assert sum("paused" in m for m in messages) == 1  # announced once, not once per second
    assert len(list(read_records(tmp_path / "l.jsonl"))) == 5


def test_the_cli_accepts_the_controls(mmlu_dir, tmp_path):
    assert (
        main(
            [
                "--engine",
                "mock",
                "--config-id",
                "S_4bit",
                "--mmlu-dir",
                str(mmlu_dir),
                "--n",
                "10",
                "--run-id",
                "g",
                "--out-dir",
                str(tmp_path),
                "--duty",
                "0.9",
                "--pause-file",
                str(tmp_path / "nope"),
            ]
        )
        == 0
    )
    assert len(list(read_records(tmp_path / "g" / "S_4bit.jsonl"))) == 10
