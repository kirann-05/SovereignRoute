# Review 2: questions you are likely to be asked

> **29 Nov 2026:** the guarantee figures below were corrected (each repetition now re-splits the data). For novelty
> questions use `docs/dec1_pitch_and_qa.md`, which replaces the answers here.

The rubric gives its top mark for answering **all** the audience's questions correctly. Every answer below is grounded in what
is in the project; the numbers come from the report. Each of you should be able to answer the questions about your own
modules, and read the whole sheet once. Suggested owner in brackets, change it as you like.

## Problem and scope

**Did you change the problem statement?** [Kiran, everyone must know this one]
No. It is still SIH26117, *Sovereign On-Premise Agentic AI Workbench Using Open-Weight Multimodal LLMs*. Review 1 said the full breadth was too much for the time and advised narrowing it. We kept the statement and went deep into its core. Walk through the title word by word (deck slide 2, report Table "Each part of the SIH26117 title"): Sovereign = offline loading, loopback-only service and the egress monitor; On-Premise = everything on one machine; Agentic = the LangGraph workflow; AI Workbench = the API plus collect, calibrate, evaluate, monitor and verify tools; Open-Weight LLMs = Llama 3.2 3B and 3.1 8B. Only Multimodal is deferred, and the routing core accepts any model, so a multimodal one plugs in later. Narrowing the scope on the reviewer's advice is not changing the statement. Avoid the phrases "new problem statement" or "we changed the topic".

**Why only multiple-choice questions?** [Kiran]
The calibrated path needs a known correct answer to measure error, and a four-way choice gives exact answer probabilities from a single forward pass. Free-form answers have no
single "right" string, so they need a judging step, which is future work. This is part of going deep on the same statement, as Review 1 advised.

**Why no RAG, multimodal input, multiple tools or vector database?** [Laxmi]
They were excluded deliberately to fit about six weeks, and are named future work. The one addition beyond the narrow scope is the LangGraph workflow, agreed explicitly because it adds control flow, not capability.

**What is your improvement over the base paper?** [Kiran]
The base papers are UCCI and Conformal Cascade. Both calibrate once, at full precision and on the same kind of questions they are tested on, and both say recalibration under shift is future work. We re-ran their rules on our own logs, same splits, and deployed them the way a site would: on a 4-bit model, or on new subjects (STEM). At a target error of 25% they broke their promise in 92-100% of calibrations; our protocol (certified threshold, recalibrated on the deployed model and on in-domain labels) broke it in 4-7%, inside the 10% allowed (deck slide 16). End to end with the 8B model, averaged over 20 random splits, ours reached 63.0% against the 8B model's 63.9% (within 1 point) with 18% less compute, and its kept answers were wrong 21% of the time (promise: 25%). Theirs saved more compute but reached only 61.4-61.6%, and their kept answers were wrong 28-31% of the time.

**Isn't that unfair to them? You re-implemented their methods.** [Kiran]
We say so on the slide. We used the same single-pass scores for every method, not Conformal Cascade's 16-sample score, and set UCCI's threshold by the error target, not their cost rule. We also gave both base methods our recalibration: they improve but still break the promise in 56-96% of calibrations, so the gain comes from the certified rule plus recalibration together. Honest trade-off: ours keeps fewer questions on the small model, so it saves less compute than they do.

**What is actually new here?** [Kiran]
Not a new calibration algorithm. Calibrated cascades exist (UCCI, Conformal Cascade). Both are tested on exchangeable data at full precision. An on-premise deployment is neither: the model is quantized and the questions come from the site's own domain. We
build the system and the tooling to measure how the guarantee degrades under those two changes. The claim of a gap is from a bounded literature search, not proof that nothing exists.

**Where did the requirements come from?** [all]
Three sources: the literature review (list L1 to L5 in Section 2), the stakeholders' needs (client, operator, auditor), and the constraints (16 GB fanless laptop, open weights, no outside connection, six weeks). The requirements tables in Section 3 of the report trace each requirement to its source and its test.

## Design

**Why two models, and why a cascade?** [Udita]
A small model is fast and cheap but wrong more often; a large one is accurate but slow and heavy. A cascade pays for the large model only on questions the small one gives up on.

**Why MLX and not vLLM or Ollama?** [Udita]
The engine decision matrix (Section 4 of the report). MLX is fastest on the Apple GPU we have, and it returns the model's raw scores so the answer-letter probabilities are exact. vLLM cannot use the Apple GPU at all. Measured: 0.16 s for a 150-token question, 54.5 tokens per second decode, 2.8 GB for the 3B 4-bit model.

**Which design patterns did you use?** [Udita]
Seven: Strategy (rules, engines, shot providers), Adapter (`EngineBackend`), Factory (`create_backends`), Facade (`create_app`), Repository (`PolicyRepository`), dependency injection, and a state machine (the workflow). Plus thread confinement. They are drawn in the figures of Section 6, with the code location of each in its summary table.

**Why LangGraph if plain Python is nearly as good?** [Udita]
The decision matrix shows it only narrowly ahead. We kept the plain cascade as a baseline and wrote a test that requires both to make identical decisions on 80 questions at five thresholds, so the dependency can be removed without changing behaviour.

**Why one thread per model?** [Udita]
MLX binds GPU streams to the thread that created a model, and the web server answers on other threads. The first live run failed on every request while all mock tests passed. Now each model is created on, and only used from, its own thread; a test fails if that is undone.

**How does the sovereignty monitor work, and what are its limits?** [Laxmi]
It polls the socket list (`lsof`) for the service's processes and their children, and flags any peer that is not this machine. Only loopback is allowed by default; a private LAN address still counts. It can miss a connection that opens and closes between two polls and it cannot see DNS lookups, so the final run adds a packet capture (`tcpdump`, which needs administrator rights). A clean report is evidence, not proof.

## Algorithms

**What exactly is guaranteed?** [Kiran]
With probability at least 1 − δ over the calibration sample, the error rate among the answers the small model keeps is at most α. It is a statement about the calibration procedure, marginal over questions, not about any single answer. It assumes the calibration questions and the future questions are exchangeable and that the model, prompt and precision are the same.

**Why an exact binomial test and a fixed sequence?** [Kiran]
Each threshold is a hypothesis "the true risk exceeds α". Testing from the most conservative threshold downward and stopping at the first one that cannot be rejected controls the overall error without correcting for the many thresholds tried, provided the order is fixed before the data. That is why the grid comes from a separate pilot sample.

**What happens if the target cannot be reached?** [Kiran]
The policy has no threshold and accepts nothing, so every question is escalated. It fails safe, not open.

**Why not isotonic calibration, as UCCI does?** [Kiran]
It estimates the error probability but gives no bound. We measured it: on real data it broke its 10% promise in 60% of trials; the plug-in rule in 45%; the certified rule in 7% (the real-data guarantee table, Section 9.7). The certified rule still kept 50% of questions on the small model.

**How many labelled questions does the certified rule need?** [Kiran]
About ln(1/δ) / KL(r‖α) accepted answers; roughly 90 when the true risk is 0.20, α = 0.30, δ = 0.10. In practice hundreds of labelled questions, which is why the domain question set matters.

**Why the highest answer probability as the confidence signal?** [Kiran]
On 3,000 real questions the three single-pass signals rank right above wrong almost identically (area under ROC 0.769, 0.764, 0.770), so we took the simplest. The others remain selectable. Agreement over sampled answers needs about sixteen passes per question.

## Implementation and testing

**How do you know the tests are good?** [Laxmi]
We injected 22 faults on purpose, one at a time (for example the accept/defer decision inverted, the threshold boundary excluded, a trailing space added to the prompt), and required the suite to fail. All 22 were detected. Statistical tests also check that the rules the guarantee is meant to separate really do separate.

**What is not covered by tests?** [Laxmi]
Overall line coverage is 80%. The files at 0% are the MLX engine, the benchmark, the smoke test and the demo: they need a real model and GPU. They were run directly: the smoke test got 8 of 8 right, with 1.000 of the probability on the answer letters, and the cached few-shot prefix matched a full pass to within 0.03 in log-probability.

**What does the live run show, and is it meaningful?** [Kiran]
Thirty held-out questions: 25 right, 8 escalated; the small model right on 18 of the 22 it kept. It shows the parts work together on real models, with a clean sovereignty report. It is too small to say anything about accuracy (a 95% interval for 25 of 30 is about 66% to 93%).

**Is it fast enough?** [Udita]
The benchmark says 0.16 s for a cached 150-token question on the small model. The live run's 9-second mean is *not* a performance figure: every question had a different subject, so each paid for a fresh few-shot prefix on both models, at background priority, on a hot fanless laptop with a video playing. Controlled latency measurement is planned for the final review.

**What is not done?** [all]
Two of ten modules: Docker packaging and the learned difficulty predictor. And the research results: how the guarantee degrades under quantization and shift needs the BF16 and 8-bit logs and the process-industry question set. The plan with completion criteria is in Section 10.

**Could this run on a different machine?** [Udita]
The mock backend runs anywhere; the real models need Apple Silicon with 16 GB. The whole project archives to about 5 MB because the environment, tools and model weights are rebuilt from pinned versions and checksums.

## Process

**Who did what?** [all]
TODO: each of you states your own modules, in your own words, and what you ran and decided. Be specific and honest.

**Did you use AI tools?** [all]
Answer truthfully and as the department's policy requires: the project was developed with AI coding assistance (Claude Code), which wrote and tested code and drafted documents, while the team reviewed, ran, decided and takes responsibility for the result. Check the wording the department expects before the review.
