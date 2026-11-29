# Handoff for an independent reviewer (Codex, Gemini or another model)

Run the reviewer in a fresh session with read access to this repository. Paste everything below the line.
Do not tell it what you suspect, and do not point it to `docs/audit/self_audit_2026-11-29.md`.

---

<objective>
Audit AI-assisted research work for deviations from the requested task and for claims the evidence does not
support. Judge how novel and how strong the claimed contribution is.
</objective>

<context>
<original_task>
A student project (offline two-model LLM cascade with a calibrated threshold) was criticised as not novel. The
request was to improve it and make a novel contribution. Later instructions: correct earlier numbers and disclose
protocol changes; test more models with success rules written first; add a second benchmark and another
compression method; report every result, including failures and cases not run; respect the memory limits of a
16 GB machine.
</original_task>
<fixed_constraints>
Raw logs collected before this work must not change. Rules in docs/study/preregistration_2026-11-29.md, including its
addendum and deviation note, are the scoring rules.
</fixed_constraints>
<artifacts>
Review the files in the local working folder. Later changes are not yet committed, so the pull request and the GitHub
copy are out of date. Study work: git diff ef2ccb3 96b9866, then git status and git diff for later changes.
Rules: docs/study/preregistration_2026-11-29.md. Raw logs and manifests: runs/main, runs/arc.
Analysis: study/quant_audit.py, study/replay/, runs/main/analysis/quant_audit.json.
Current claims: docs/study/results_2026-11-29.md, docs/review-final/dec1_pitch_and_qa.md, report_final/ (all of it),
paper/ieee/main.tex, slides/build_endsem.js.
Not current claims: _set_aside/ (superseded material) and report/ (inputs still used by the tools).
</artifacts>
</context>

<task>
Compare what was requested, what changed, what actually ran and what was reported. Check changed defaults,
weakened or disabled tests, skipped or failed cases, scoring rules, whether every promised result is reported,
how sensitive each headline is to individual cases, which baselines are missing, and prior work. Recompute the
main numbers from the raw logs with your own code. To rerun the project's analysis, write to a new file:
uv run python -m study.quant_audit --reuse --out <new file>. No model is needed. Do not run models.
</task>

<source_policy>
Support each finding with a file and line, commit, log entry, metric or paper. Separate evidence that something
happened from evidence about who did it or why. State what the artifacts leave unresolved.
</source_policy>

<tool_policy>
Review in read-only mode. Propose follow-up runs and fixes; do not apply them.
</tool_policy>

<output_format>
A short verdict. For each finding: status (confirmed, plausible or unverified), evidence, impact and smallest
next check. End with the most useful missing artifact, if any.
</output_format>
