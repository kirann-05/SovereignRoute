from study import prompts
from study.prompts import build_prefix, build_query, format_question, pretty_subject, template_fingerprint
from study.records import McItem


def item(gold="B", subject="college_physics", q="What is 1 + 1?"):
    return McItem(dataset="mmlu", item_id="x", subject=subject, group="stem", question=q,
                  choices=("1", "2", "3", "4"), gold=gold)


def test_exact_text_of_a_prompt():
    shot, q = item(), item(gold="C", q="Pick three.")
    text = build_prefix("college_physics", [shot]) + build_query(q)
    assert text == (
        "The following are multiple choice questions (with answers) about college physics.\n\n"
        "What is 1 + 1?\nA. 1\nB. 2\nC. 3\nD. 4\nAnswer: B\n\n"
        "Pick three.\nA. 1\nB. 2\nC. 3\nD. 4\nAnswer:"
    )


def test_query_ends_exactly_at_the_colon():
    # The answer token is " A" with its own leading space. Any trailing space or newline here would
    # make the model predict a different token and silently wreck every confidence signal.
    q = build_query(item())
    assert q.endswith("Answer:") and q == q.rstrip()


def test_only_shots_show_the_answer():
    assert format_question(item(gold="D"), with_answer=True).endswith("Answer: D")
    assert format_question(item(gold="D"), with_answer=False).endswith("Answer:")


def test_subject_names_are_readable():
    assert pretty_subject("high_school_us_history") == "high school us history"


def test_fingerprint_is_stable_and_notices_format_changes(monkeypatch):
    first = template_fingerprint()
    assert first == template_fingerprint() and len(first) == 64
    monkeypatch.setattr(prompts, "format_question", lambda it, with_answer: "different")
    assert template_fingerprint() != first
