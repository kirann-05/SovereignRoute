// Build the Review 2 PowerPoint deck from the same figures and generated numbers as the report.
//   cd slides && npm ci && cd ..                           (once; pptxgenjs pinned in slides/package-lock.json)
//   uv run --with matplotlib python slides/make_charts.py   (the two result charts)
//   node slides/build_pptx.js
// Numbers come from report/generated/macros.tex (written by scripts/gen_report_tables.py); the two result charts
// are drawn by slides/make_charts.py from the same files (run it first).
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");

const ROOT = path.resolve(__dirname, "..");
const FIG = (n) => path.join(ROOT, "report", "figures", n);
const OUT = path.join(ROOT, "slides", "SovereignRoute_Review2.pptx");
const THEME_JS = process.env.PPTX_APPLY_THEME; // path to the pptx skill's apply_theme.js (optional)

// ---------------------------------------------------------------- data from the generated report files
const macros = {};
const macroText = ["report/generated/macros.tex", "paper/ieee/generated/numbers.tex"]
  .map((f) => fs.readFileSync(path.join(ROOT, f), "utf8")).join("\n");
for (const line of macroText.split("\n")) {
  const m = line.match(/\\newcommand\{\\(\w+)\}\{(.*)\}$/);
  if (m) macros[m[1]] = m[2].replace(/\\%/g, "%").replace(/\\,/g, ",");
}

function pngSize(file) {
  const b = fs.readFileSync(file);
  return { w: b.readUInt32BE(16), h: b.readUInt32BE(20) };
}
// Fit an image into a box, keeping its aspect ratio, centred in the box.
function fit(file, x, y, w, h) {
  const s = pngSize(file);
  const r = Math.min(w / s.w, h / s.h);
  const iw = s.w * r, ih = s.h * r;
  return { path: file, x: x + (w - iw) / 2, y: y + (h - ih) / 2, w: iw, h: ih };
}

// ---------------------------------------------------------------- theme
const THEME = {
  name: "SovereignRoute",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "1B2A2F", lt1: "FFFFFF", dk2: "0E3B43", lt2: "EEF4F3",
    accent1: "0F766E", accent2: "D97706", accent3: "B91C1C", accent4: "4B6B73",
    accent5: "7FB3AE", accent6: "C9D9D6", hlink: "0F766E", folHlink: "4B6B73",
  },
};
const H = THEME.colors; // hex values, for options that take hex only

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5 in
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "SovereignRoute: Review 2";
pres.author = "Kiran Patil, Udita Banchhode, Laxmi Bankadamani, Pramod";
// Scheme colors when the theme can be written into the file (the pptx skill's apply_theme.js); plain hex otherwise,
// so the deck looks the same when rebuilt anywhere with only `npm ci`.
const C = THEME_JS ? pres.SchemeColor : { text1: H.dk1, text2: H.dk2, accent1: H.accent1, accent2: H.accent2 };

const FOOT = "SIH26117 · SovereignRoute · Senior Design Project Review 2";
pres.defineSlideMaster({
  title: "DARK",
  background: { color: H.dk2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 2.1, w: 11.7, h: 1.4, fontFace: "Cambria", fontSize: 44, bold: true, color: H.lt1, valign: "bottom" }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 3.6, w: 11.7, h: 2.6, fontFace: "Calibri", fontSize: 20, color: H.accent6, valign: "top" }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: H.lt1 },
  margin: [0.5, 0.6, 0.7, 0.6],
  slideNumber: { x: 12.3, y: 7.0, w: 0.6, h: 0.3, fontFace: "Calibri", fontSize: 10, color: H.accent4, align: "right" },
  objects: [
    { text: { text: FOOT, options: { x: 0.6, y: 7.0, w: 8, h: 0.3, fontFace: "Calibri", fontSize: 10, color: H.accent4 } } },
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.35, w: 12.1, h: 0.9, fontFace: "Cambria", fontSize: 32, bold: true, color: H.dk2, valign: "middle" }, text: "" } },
  ],
});

// ---------------------------------------------------------------- helpers
const BODY = 18;
function content(title, section) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(title, { placeholder: "title" });
  return s;
}
function card(s, x, y, w, h, fill) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill || H.lt2 }, line: { color: fill || H.lt2 } });
}
function bullets(s, items, x, y, w, h, size) {
  s.addText(items.map((t, i) => ({ text: t, options: { bullet: true, breakLine: i < items.length - 1 } })),
    { x, y, w, h, fontSize: size || BODY, color: C.text1, valign: "top", paraSpaceAfter: 8, isTextBox: true });
}
function stat(s, x, y, w, big, label, color) {
  s.addText(big, { x, y, w, h: 0.9, fontFace: "Cambria", fontSize: 40, bold: true, color: color || C.accent1, margin: 0, isTextBox: true });
  s.addText(label, { x, y: y + 0.9, w, h: 0.7, fontSize: 15, color: C.text2, margin: 0, valign: "top", isTextBox: true });
}
function chip(s, x, y, text, fill) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 1.35, h: 0.36, rectRadius: 0.18, fill: { color: fill }, line: { color: fill } });
  s.addText(text, { x, y, w: 1.35, h: 0.36, fontSize: 12, bold: true, color: H.lt1, align: "center", valign: "middle", margin: 0, isTextBox: true });
}

// ================================================================ 1. title (the department's standard first page)
pres.addSection({ title: "Opening" });
let s = pres.addSlide({ sectionTitle: "Opening" });
s.background = { color: "FFFFFF" };
s.addImage(fit(path.join(ROOT, "slides", "figures", "kle_tech_logo.png"), 4.3, 0.3, 4.73, 1.1));
s.addText("7th Semester Senior Design Project", { x: 0.6, y: 1.5, w: 12.13, h: 0.45, fontFace: "Calibri", fontSize: 20, bold: true, color: "64748B", align: "center", margin: 0, isTextBox: true });
s.addText("Sovereign On-Premise Agentic AI Workbench Using Open-Weight Multimodal LLMs",
  { x: 0.9, y: 2.0, w: 11.53, h: 1.7, fontFace: "Cambria", fontSize: 38, bold: true, color: "111827", align: "center", valign: "middle", margin: 0, isTextBox: true });
s.addText([{ text: "Project Guide: ", options: { color: "475569" } }, { text: "Nirmala Patil", options: { bold: true, color: "111827" } }],
  { x: 0.6, y: 3.8, w: 12.13, h: 0.5, fontFace: "Calibri", fontSize: 22, align: "center", margin: 0, isTextBox: true });
const team = [["Laxmi Bankadamani", "01FE23BCS146"], ["Udita Banchhode", "01FE23BCS095"], ["Kiran Patil", "01FE24BCI407"], ["Pramod", "01FE21BCS056"]];
const cell = (t, bold) => ({ text: t, options: { bold: !!bold, align: "center", valign: "middle" } });
s.addTable([[cell("Name", true), cell("USN", true)], ...team.map(([n, u]) => [cell(n), cell(u)])],
  { x: 1.2, y: 4.55, w: 10.93, colW: [5.6, 5.33], rowH: 0.46, fontFace: "Calibri", fontSize: 18, color: "1F2937",
    border: { type: "solid", pt: 1, color: "000000" }, fill: { color: "FFFFFF" } });
s.addNotes("Problem statement SIH26117 (MRPL). The title on this slide is the problem statement itself: everything in this deck is a deeper treatment of that same statement. Review 2, 15 October 2026.");

// ================================================================ 2. same problem statement
pres.addSection({ title: "Same problem statement" });
s = content("Same problem statement, studied in depth", "Same problem statement");
s.addText("Every word of SIH26117 maps to something we built and can demonstrate. One part is deferred, and the reason is stated.",
  { x: 0.6, y: 1.25, w: 12.1, h: 0.5, fontSize: 16, color: C.text2, isTextBox: true, margin: 0 });
const rows = [
  ["Sovereign", "Nothing leaves the machine: offline model loading, loopback-only service, an egress monitor that proves it", "Built", H.accent1],
  ["On-Premise", "Both models and the whole service run on one local machine; no cloud API anywhere", "Built", H.accent1],
  ["Agentic", "LangGraph workflow: classify, answer, verify, escalate, finalize, with a trace of the steps", "Built", H.accent1],
  ["AI Workbench", "Web API plus operator tools: collect, calibrate, evaluate, monitor, verify models", "Built", H.accent1],
  ["Open-Weight LLMs", "Llama 3.2 3B and Llama 3.1 8B, at full and reduced precision, pinned by revision", "Built", H.accent1],
  ["Multimodal", "Deferred: Review 1 found the full scope too broad for the time; named as future work", "Deferred", H.accent2],
];
rows.forEach(([k, v, st, col], i) => {
  const y = 1.95 + i * 0.78;
  card(s, 0.6, y, 12.1, 0.66, i % 2 ? H.lt1 : H.lt2);
  s.addText(k, { x: 0.8, y, w: 2.6, h: 0.66, fontFace: "Cambria", fontSize: 18, bold: true, color: C.text2, valign: "middle", margin: 0, isTextBox: true });
  s.addText(v, { x: 3.5, y, w: 7.5, h: 0.66, fontSize: 16, color: C.text1, valign: "middle", margin: 0, isTextBox: true });
  chip(s, 11.15, y + 0.15, st, col);
});
s.addNotes("This is the most important slide. We did not change the problem statement. Each word of its title is implemented and demonstrable; multimodal input is the only part deferred, because Review 1 asked us to narrow the scope. Narrowing the scope is not changing the statement.");

// ================================================================ 3. depth over breadth
s = content("Why depth, not breadth", "Same problem statement");
card(s, 0.6, 1.5, 3.8, 4.9);
s.addText("Review 1 said", { x: 0.85, y: 1.7, w: 3.3, h: 0.5, fontFace: "Cambria", fontSize: 20, bold: true, color: C.text2, margin: 0, isTextBox: true });
bullets(s, ["Full statement (multimodal, retrieval, many tools) is too broad for 4 to 6 weeks", "Narrow it to something defensible"], 0.85, 2.3, 3.3, 3.8, 17);
s.addShape(pres.shapes.RIGHT_ARROW, { x: 4.6, y: 3.6, w: 0.7, h: 0.6, fill: { color: H.accent5 }, line: { color: H.accent5 } });
card(s, 5.5, 1.5, 7.2, 4.9);
s.addText("So we took the core of the same statement", { x: 5.75, y: 1.7, w: 6.7, h: 0.5, fontFace: "Cambria", fontSize: 20, bold: true, color: C.text2, margin: 0, isTextBox: true });
bullets(s, [
  "A sovereign workbench must decide which local model answers a question. That decision is its core.",
  "We made the decision trustworthy: a threshold with a stated, checkable error guarantee",
  "We made sovereignty provable: a monitor that shows no outside connection",
  "Multimodal input, retrieval and extra tools plug into this same core later",
], 5.75, 2.3, 6.7, 3.9, 17);
s.addNotes("Depth over breadth was the reviewer's own advice. The decision layer we built is what every other feature of the workbench would run through.");

// ================================================================ 4. problem
pres.addSection({ title: "Problem and requirements" });
s = content("The problem: local models are over-confident", "Problem and requirements");
stat(s, 0.8, 1.7, 3.6, macros.realMeanConfidence, "average confidence of the 3B model");
stat(s, 4.6, 1.7, 3.6, macros.realAccuracy, "its actual accuracy");
stat(s, 8.4, 1.7, 4.0, macros.realN, "real MMLU questions measured", C.text2);
card(s, 0.6, 3.9, 12.1, 2.5);
bullets(s, [
  "A cascade asks the small model first and the large one only when the small one is unsure",
  "\"Unsure\" is usually a hand-tuned confidence threshold, and confidence overstates accuracy",
  "Our approach: a threshold with a guarantee: with probability ≥ 1 − δ, kept answers have error ≤ α",
], 0.85, 4.1, 11.6, 2.2, 16);
s.addNotes("Numbers are from our own logs of the 3B 4-bit model.");

// ================================================================ 5. literature
s = content("What the literature leaves open", "Problem and requirements");
const lit = [
  ["UCCI, Conformal Cascade", "Calibrated cascades", "Tested on exchangeable data at full precision"],
  ["Proskurina et al.; Cacioli", "4-bit quantization shifts confidence", "No cascade"],
  ["DS-CP", "Conformal prediction under domain shift", "No cascade"],
  ["Zellinger and Thomson", "50 to 100 labels halve calibration error", "No certified bound"],
  ["RouterBench", "Routing benchmark", "No local small models"],
];
const hdr = (t) => ({ text: t, options: { bold: true, color: H.lt1, fill: { color: H.dk2 } } });
s.addTable([[hdr("Work"), hdr("Does"), hdr("Leaves open")], ...lit.map((r) => r.map((t) => ({ text: t })))],
  { x: 0.6, y: 1.5, w: 12.1, colW: [3.6, 4.2, 4.3], fontSize: 17, color: C.text1, border: { type: "solid", pt: 0.5, color: H.accent6 }, rowH: 0.62, fill: { color: H.lt1 } });
s.addText("Gap: nobody tests whether a cascade's guarantee survives quantization and a change of domain, which is exactly what an on-premise deployment faces.",
  { x: 0.6, y: 5.3, w: 12.1, h: 0.9, fontSize: 16, italic: true, color: C.accent1, isTextBox: true, margin: 0 });

// ================================================================ 6. requirements
s = content("Requirements, traced to the problem statement", "Problem and requirements");
card(s, 0.6, 1.4, 5.9, 3.65);
s.addText("Functional (12, each traced to a paper or need)", { x: 0.85, y: 1.5, w: 5.4, h: 0.45, fontFace: "Cambria", fontSize: 17, bold: true, color: C.text2, margin: 0, isTextBox: true });
bullets(s, ["Answer a question over HTTP with tier, confidence, time", "Small model first; large only when the policy defers", "Calibrate the policy from logs of the deployed model", "Agentic workflow with a trace (Agentic)", "Detect any outside connection (Sovereign)", "Collect, evaluate, verify models (Workbench)"], 0.85, 2.0, 5.4, 3.0, 14);
card(s, 6.8, 1.4, 5.9, 3.65);
s.addText("Non-functional (10, each measurable)", { x: 7.05, y: 1.5, w: 5.4, h: 0.45, fontFace: "Cambria", fontSize: 17, bold: true, color: C.text2, margin: 0, isTextBox: true });
bullets(s, ["Reliability: guarantee violated at most δ of the time", "Sovereignty: zero outside connections", "Performance: small tier under 1 s (0.16 s measured)", "Maintainability: lint-clean, at least 80% coverage", "Portability, reproducibility, security, usability", "Bounded scalability: one machine, queued requests"], 7.05, 2.0, 5.4, 3.0, 14);
card(s, 0.6, 5.2, 5.9, 1.6, "FDF0E1");
s.addText([
  { text: "Constraints (7): ", options: { bold: true, color: H.accent2 } },
  { text: "one fanless 16 GB laptop; open-weight models only; no network while answering; no GPU server; about six weeks; fixed scope exclusions; Python + MLX" },
], { x: 0.8, y: 5.3, w: 5.5, h: 1.4, fontSize: 13, color: C.text1, valign: "top", isTextBox: true, margin: 0 });
card(s, 6.8, 5.2, 5.9, 1.6, "FDF0E1");
s.addText([
  { text: "Assumptions (7): ", options: { bold: true, color: H.accent2 } },
  { text: "four-option multiple choice; calibration data from the deployed model; labels available for calibration; one user at a time; weights trusted once checksummed; same few-shot examples; trusted machine" },
], { x: 7.0, y: 5.3, w: 5.5, h: 1.4, fontSize: 13, color: C.text1, valign: "top", isTextBox: true, margin: 0 });
s.addNotes("Requirements come from the review of ten papers (report Section 2-3); the report's tables give the source, the module and the test for each one.");

// ================================================================ 6b. design principles
pres.addSection({ title: "Design" });
s = content("Design principles, each with evidence", "Design");
const prin = [
  ["Separation of concerns", "Interface, logic, infrastructure and offline study are separate layers", "The study imports nothing from the service"],
  ["Single responsibility", "Each module has one reason to change", "Largest file 268 lines; no module mixes serving and calibration"],
  ["Open / closed", "New rules or models added without editing callers", "Bonferroni rule added as one class"],
  ["Dependency inversion", "High-level code receives its collaborators", "Every service test runs on the mock"],
  ["Fail-safe defaults", "When in doubt, escalate or refuse", "Uncertifiable target escalates everything"],
  ["Explicit contracts", "Every message has a validated shape", "Pydantic models; generated OpenAPI; 422 on bad input"],
  ["Reproducibility", "Anything affecting a result is pinned", "Lock files, model revisions, seeds, run manifests"],
  ["Sovereignty by design", "Nothing needs the network at run time", "Offline loading; loopback only; monitor report"],
];
s.addTable([[hdr("Principle"), hdr("Meaning here"), hdr("Evidence (checkable)")], ...prin.map((r) => r.map((t, k) => ({ text: t, options: k === 0 ? { bold: true } : {} })))],
  { x: 0.6, y: 1.35, w: 12.1, colW: [2.7, 4.6, 4.8], fontSize: 13, color: C.text1, border: { type: "solid", pt: 0.5, color: H.accent6 }, rowH: 0.52 });
s.addText("Ten principles in the report (Section 4.1), with where each is applied; choices between designs use weighted decision matrices (slide 11).",
  { x: 0.6, y: 6.35, w: 12.1, h: 0.45, fontSize: 12, color: C.text2, isTextBox: true, margin: 0 });

// ================================================================ 7. architecture
s = content("Architecture", "Design");
s.addImage(fit(FIG("02_architecture.png"), 0.6, 1.3, 7.0, 5.5));
bullets(s, ["Serving path: API, cascade or workflow, policy, two model backends", "Study path: collect logs, analyse, calibrate, write the policy the service loads", "Layers point downward only; the study never imports the service"], 7.9, 1.6, 4.8, 4.8, 17);

// ================================================================ 8. patterns
s = content("Seven design patterns, drawn in UML", "Design");
const pats = [["Strategy", "rules, engines"], ["Adapter", "EngineBackend"], ["Factory", "create_backends"], ["Facade", "create_app"], ["Repository", "PolicyRepository"], ["Injection", "app, collector"], ["State machine", "LangGraph workflow"]];
s.addTable([[hdr("Pattern"), hdr("Where")], ...pats.map(([a, b]) => [{ text: a }, { text: b, options: { fontFace: "Courier New" } }])],
  { x: 0.6, y: 1.5, w: 4.8, colW: [2.0, 2.8], fontSize: 16, color: C.text1, border: { type: "solid", pt: 0.5, color: H.accent6 }, rowH: 0.48 });
s.addText("Plus thread confinement: one thread per model, found necessary by a real failure", { x: 0.6, y: 5.6, w: 4.8, h: 0.8, fontSize: 14, color: C.text2, isTextBox: true, margin: 0 });
s.addImage(fit(FIG("03_class_backend.png"), 5.7, 1.3, 7.0, 5.5));

// ================================================================ 8b. API structure
s = content("API structure", "Design");
const eps = [["GET /health", "Status, models, calibrated?"], ["GET /policy", "Rule, threshold, α, δ, provenance"], ["POST /answer", "Answer, tier, confidence, escalated, latency"], ["POST /agent/run", "Same, plus the workflow trace"]];
s.addText("Web API (offered, FastAPI)", { x: 0.6, y: 1.3, w: 6.2, h: 0.4, fontFace: "Cambria", fontSize: 17, bold: true, color: C.text2, margin: 0, isTextBox: true });
s.addTable([[hdr("Endpoint"), hdr("Returns")], ...eps.map(([a, b]) => [{ text: a, options: { fontFace: "Courier New" } }, { text: b }])],
  { x: 0.6, y: 1.75, w: 6.2, colW: [2.2, 4.0], fontSize: 13, color: C.text1, border: { type: "solid", pt: 0.5, color: H.accent6 }, rowH: 0.42 });
s.addText([
  { text: "Validated contract: ", options: { bold: true } }, { text: "Pydantic models → OpenAPI at /docs; 400 unknown subject, 422 malformed", options: { breakLine: true } },
  { text: "Library APIs used: ", options: { bold: true } }, { text: "MLX, mlx-lm (models), LangGraph (workflow), SciPy, scikit-learn (statistics)", options: { breakLine: true } },
  { text: "OS APIs used: ", options: { bold: true } }, { text: "lsof / sockets (monitor), threads (one per model)", options: { breakLine: true } },
  { text: "Remote APIs: ", options: { bold: true } }, { text: "none at run time (sovereign); command-line tools for collect, calibrate, evaluate" },
], { x: 0.6, y: 4.0, w: 6.2, h: 2.7, fontSize: 13, color: C.text1, valign: "top", paraSpaceAfter: 6, isTextBox: true, margin: 0 });
s.addImage(fit(FIG("06_sequence_answer.png"), 7.0, 1.3, 5.7, 5.5));
s.addNotes("The rubric asks for the structure of APIs: web, library and operating-system APIs. The UML sequence diagram on the right shows one /answer request end to end.");

// ================================================================ 9. decisions
s = content("Design decisions by weighted matrix", "Design");
const dec = [["Inference engine", "MLX", "4.40", "Fastest on this GPU; exact answer probabilities"], ["Deferral rule", "Learn-then-Test", "4.15", "Only rule whose guarantee is a bound"], ["Web framework", "FastAPI", "4.45", "Validation and generated documentation"], ["Workflow", "LangGraph", "4.25", "Traceable steps (narrow win, plain baseline kept)"], ["Log format", "JSON Lines", "4.35", "Crash-safe append, readable"], ["Sovereignty check", "lsof + capture", "3.70", "Continuous checks plus ground truth"]];
s.addTable([[hdr("Decision"), hdr("Chosen"), hdr("Score"), hdr("Why")], ...dec.map((r) => r.map((t) => ({ text: t })))],
  { x: 0.6, y: 1.5, w: 12.1, colW: [2.6, 2.4, 1.1, 6.0], fontSize: 17, color: C.text1, border: { type: "solid", pt: 0.5, color: H.accent6 }, rowH: 0.62 });
s.addText("Criteria: performance, scalability, reliability, maintainability, sovereignty fit. Scores 1 to 5, weighted; an equal-weight column tests sensitivity (report, Section 4).",
  { x: 0.6, y: 6.1, w: 12.1, h: 0.6, fontSize: 13, color: C.text2, isTextBox: true, margin: 0 });

// ================================================================ 10. algorithm
s = content("Detailed design: candidates, choice and pseudocode", "Design");
card(s, 0.6, 1.35, 6.0, 4.75);
s.addText([
  { text: "Learn-then-Test (pseudocode)", options: { bold: true, fontFace: "Cambria", fontSize: 17, color: H.dk2, breakLine: true } },
  { text: "Input:  scores s, correctness c, α, δ,", options: { breakLine: true } },
  { text: "        grid θ1 < … < θm fixed in advance", options: { breakLine: true } },
  { text: "Output: threshold θ (or ∞: accept nothing)", options: { breakLine: true } },
  { text: "for j = m down to 1:", options: { breakLine: true } },
  { text: "    n = answers kept at θj", options: { breakLine: true } },
  { text: "    e = wrong answers among them", options: { breakLine: true } },
  { text: "    if n = 0 or P[Bin(n, α) ≤ e] > δ:  stop", options: { breakLine: true } },
  { text: "    θ = θj", options: { breakLine: true } },
  { text: "return θ" },
], { x: 0.8, y: 1.45, w: 5.7, h: 4.6, fontFace: "Courier New", fontSize: 13.5, color: C.text1, valign: "top", paraSpaceAfter: 5, isTextBox: true });
const cands = [
  ["Threshold rule", "fixed; plug-in; Platt scaling; isotonic (UCCI); conformal set (Conformal Cascade); Learn-then-Test", "Learn-then-Test"],
  ["Confidence signal", "top probability; margin; entropy; token log-prob; sample agreement; learned predictor", "Top probability"],
  ["Routing", "preference router; verifier cascade; calibrated cascade", "Calibrated cascade"],
  ["Connection check", "socket polling; packet capture; firewall", "Polling + capture"],
  ["Sampling, grid", "random / stratified / nested; grid from pilot", "Nested; pilot grid"],
];
s.addTable([[hdr("Module"), hdr("Candidates considered"), hdr("Selected")], ...cands.map((r) => r.map((t, k) => ({ text: t, options: k === 2 ? { bold: true, color: H.accent1 } : {} })))],
  { x: 6.85, y: 1.35, w: 5.85, colW: [1.45, 2.95, 1.45], fontSize: 11, color: C.text1, border: { type: "solid", pt: 0.5, color: H.accent6 }, rowH: 0.5 });
s.addText("Why LTT: the only candidate whose guarantee is a bound, not an estimate; exact binomial test, fails safe. Report Section 8: candidates for 10 modules, the mathematical model, and 8 algorithms with inputs and outputs.",
  { x: 0.6, y: 6.2, w: 12.1, h: 0.6, fontSize: 12, color: C.text2, isTextBox: true, margin: 0 });

// ================================================================ 11. implementation
pres.addSection({ title: "Implementation and results" });
s = content("Implementation status", "Implementation and results");
stat(s, 0.8, 1.35, 2.8, `${macros.modulesDone} / ${macros.modulesTotal}`, "modules built (80%; rubric asks 50-60%)");
stat(s, 3.8, 1.35, 2.8, macros.testsPassed, "automated tests, all passing");
stat(s, 6.8, 1.35, 2.8, macros.coveragePercent, "line coverage (95-100% service)");
stat(s, 9.8, 1.35, 2.8, "22 / 22", "injected faults caught", C.accent2);
const mods = [["M1 API facade", "built"], ["M2 Cascade router", "built"], ["M3 Policy and calibration", "built"], ["M4 Model backends", "built"], ["M5 Agent workflow", "built"], ["M6 Study pipeline", "built"], ["M7 Sovereignty monitor", "built"], ["M8 Evaluation harness", "built"], ["M9 Packaging (Docker)", "planned"], ["M10 Difficulty predictor", "planned"]];
mods.forEach(([m, st], i) => {
  const col = i < 5 ? 0 : 1;
  const y = 3.25 + (i % 5) * 0.52;
  const x = 0.6 + col * 6.2;
  s.addText(m, { x, y, w: 4.3, h: 0.45, fontSize: 15, color: C.text1, valign: "middle", margin: 0, isTextBox: true });
  chip(s, x + 4.4, y + 0.05, st, st === "built" ? H.accent1 : H.accent2);
});
card(s, 0.6, 5.95, 12.1, 0.85);
s.addText([
  { text: "Coding standards: ", options: { bold: true, color: H.accent1 } },
  { text: "object-oriented Python with type hints; PEP 8 naming; ruff lint and format with 0 issues; a docstring on every module; comments give reasons; frozen value objects; explicit error messages." },
], { x: 0.8, y: 6.0, w: 11.7, h: 0.75, fontSize: 13, color: C.text1, valign: "middle", isTextBox: true, margin: 0 });

// ================================================================ 12. testing
s = content("Testing: proving the tests catch faults", "Implementation and results");
card(s, 0.6, 1.5, 6.0, 4.9);
bullets(s, ["Unit tests for every rule, signal and parser", "Statistical validity: the certified rule keeps its promise; plug-in rules must fail", "Integration: logs to calibration to running app to harness", "Concurrency and live runs on real models", "Fault injection: 22 deliberate bugs, all 22 detected"], 0.85, 1.7, 5.5, 4.6, 17);
card(s, 6.9, 1.5, 5.8, 4.9, "FDF0E1");
s.addText("A bug only real models could show", { x: 7.15, y: 1.7, w: 5.3, h: 0.5, fontFace: "Cambria", fontSize: 20, bold: true, color: C.accent2, margin: 0, isTextBox: true });
s.addText("Every request failed on the first live run: MLX binds GPU streams to the thread that created a model, and the web server answers on other threads. All mock tests had passed. Fixed by giving each model its own thread; a new test fails if the bug returns.",
  { x: 7.15, y: 2.3, w: 5.3, h: 3.9, fontSize: 15, color: C.text1, valign: "top", isTextBox: true, margin: 0 });

// ================================================================ 13. results
s = content(`Results on ${macros.realN} real questions`, "Implementation and results");
s.addImage(fit(path.join(ROOT, "slides", "figures", "riskcov.png"), 0.6, 1.35, 6.2, 4.8));
s.addImage(fit(path.join(ROOT, "slides", "figures", "violations.png"), 6.9, 1.35, 5.8, 4.8));
s.addText(`Only the certified rule keeps its 10% promise (${macros.realViolLtt} of trials broken) while still answering ${macros.realKeptLtt} of questions on the small model.`,
  { x: 0.6, y: 6.3, w: 12.1, h: 0.5, fontSize: 15, italic: true, color: C.accent1, isTextBox: true, margin: 0 });

// ================================================================ 14. head to head with the base papers
s = content("Head-to-head with the base papers", "Implementation and results");
s.addImage(fit(path.join(ROOT, "slides", "figures", "head_to_head.png"), 0.5, 1.3, 6.6, 4.9));
const cmp = JSON.parse(fs.readFileSync(path.join(ROOT, "runs", "main", "analysis", "comparison.json"), "utf8"));
// Percent to one decimal with halves rounded up, as in the paper and report (63.85 -> 63.9).
const pct1 = (x) => (Math.round(1000 * x + 1e-6) / 10).toFixed(1);
const cas = cmp.cascade.filter((r) => r.alpha === null || Math.abs(r.alpha - 0.25) < 1e-9);
const casName = { "Always 8B (4-bit)": "Always 8B", "Always 3B (4-bit)": "Always 3B", "UCCI-style isotonic, calibrated at BF16": "UCCI-style",
  "Conformal-Cascade-style, calibrated at BF16": "Conformal Cascade-style", "Ours: LTT, recalibrated at 4-bit": "Ours" };
const casRows = cas.map((r) => {
  const ours = r.method.startsWith("Ours");
  const o = ours ? { bold: true, color: H.accent1 } : {};
  return [casName[r.method], `${pct1(r.accuracy)}%`, r.kept_error === null ? "\u2013" : `${(100 * r.kept_error).toFixed(0)}%`,
    `${(100 * r.compute).toFixed(0)}%`].map((t) => ({ text: t, options: o }));
});
s.addText("End to end with the 8B model", { x: 7.3, y: 1.35, w: 5.4, h: 0.45, fontFace: "Cambria", fontSize: 18, bold: true, color: C.text2, margin: 0, isTextBox: true });
s.addTable([[hdr("Method"), hdr("Accuracy"), hdr("3B wrong"), hdr("Compute")], ...casRows],
  { x: 7.3, y: 1.9, w: 5.4, colW: [2.2, 1.1, 1.1, 1.0], fontSize: 14, color: C.text1, border: { type: "solid", pt: 0.5, color: H.accent6 }, rowH: 0.45 });
const ours = cas.find((r) => r.method.startsWith("Ours"));
s.addText(`Ours is within ${(pct1(cas[0].accuracy) - pct1(ours.accuracy)).toFixed(1)} points of the 8B model's accuracy with ${(100 * (1 - ours.compute)).toFixed(0)}% less compute, and keeps its error promise. The base methods save more compute, but lose more accuracy and their kept answers break the 25% promise.`,
  { x: 7.3, y: 4.85, w: 5.4, h: 1.3, fontSize: 14, color: C.text1, isTextBox: true, margin: 0, valign: "top" });
s.addText("Base methods re-implemented on the same logs and splits (single-pass scores; not the authors' code). 3B wrong: error of the answers the 3B model kept. Compute: measured time vs always 8B. Averaged over 20 random splits (400 test questions each).",
  { x: 0.6, y: 6.35, w: 12.1, h: 0.5, fontSize: 11, color: C.text2, isTextBox: true, margin: 0 });
s.addNotes("This is the improvement over the base papers. UCCI and Conformal Cascade calibrate once, at full precision and in-distribution, and both say recalibration under shift is future work. Deployed that way on a quantized model or new subjects, their kept answers break the promised error in 84-100% of calibrations. Our protocol (certified threshold, recalibrated on the deployed model and on in-domain labels) breaks it in 1-6%, inside the 10% allowed, and its cascade comes within about 1 point of the 8B model's accuracy at 18% less compute (average of 20 splits). Honest trade-off: we keep fewer answers on the small model.");

// ================================================================ 14. demo
s = content("Live demonstration", "Implementation and results");
const steps = ["Service contract at /docs, policy with provenance at /policy", "An easy question: answered by the small model, large never called", "A hard question: escalated to the large model", "/agent/run: the agentic workflow and its trace", "Sovereignty monitor: no connection to anything but this machine", "Recorded live run: 30 held-out questions, 25 right, 8 escalated"];
steps.forEach((t, i) => {
  const y = 1.5 + i * 0.82;
  s.addShape(pres.shapes.OVAL, { x: 0.7, y, w: 0.55, h: 0.55, fill: { color: H.accent1 }, line: { color: H.accent1 } });
  s.addText(String(i + 1), { x: 0.7, y, w: 0.55, h: 0.55, fontSize: 16, bold: true, color: H.lt1, align: "center", valign: "middle", margin: 0, isTextBox: true });
  s.addText(t, { x: 1.5, y, w: 11.2, h: 0.55, fontSize: 17, color: C.text1, valign: "middle", margin: 0, isTextBox: true });
});
s.addText(`First results (target risk 0.30, allowed 0.10): calibrating at BF16 and deploying at 4-bit raised the certified rule's violation rate from ${macros.gvrLTTQuantQuantAThirty} to ${macros.gvrLTTFullQuantAThirty}; a shift to STEM from ${macros.gvrLTTNoneThirty} to ${macros.gvrLTTShiftThirty}.`,
  { x: 0.6, y: 6.4, w: 12.1, h: 0.5, fontSize: 13, color: C.text2, isTextBox: true, margin: 0 });

// ================================================================ 15. tools and plan
pres.addSection({ title: "Close" });
s = content("Tools used, and the plan to Review 3", "Close");
card(s, 0.6, 1.5, 5.9, 4.9);
s.addText("Tools", { x: 0.85, y: 1.65, w: 5.4, h: 0.5, fontFace: "Cambria", fontSize: 20, bold: true, color: C.text2, margin: 0, isTextBox: true });
s.addText([
  { text: "Design: ", options: { bold: true } }, { text: "PlantUML (9 UML diagrams); weighted decision matrices", options: { breakLine: true } },
  { text: "Testing: ", options: { bold: true } }, { text: "pytest, pytest-cov, fault injection", options: { breakLine: true } },
  { text: "Report: ", options: { bold: true } }, { text: "LaTeX (43-page report, IEEE paper draft)", options: { breakLine: true } },
  { text: "Development: ", options: { bold: true } }, { text: "terminal (zsh), Python 3.12, uv, Git, ruff; VS Code for code review", options: { breakLine: true } },
  { text: "Runtime: ", options: { bold: true } }, { text: "MLX, FastAPI, LangGraph" },
], { x: 0.85, y: 2.25, w: 5.4, h: 4.0, fontSize: 15, color: C.text1, valign: "top", paraSpaceAfter: 9, isTextBox: true, margin: 0 });
card(s, 6.8, 1.5, 5.9, 4.9);
s.addText("Next three to four weeks", { x: 7.05, y: 1.65, w: 5.4, h: 0.5, fontFace: "Cambria", fontSize: 20, bold: true, color: C.text2, margin: 0, isTextBox: true });
bullets(s, ["Head-to-head on the refinery question set", "Domain question set and shift experiments", "Controlled latency; packet-capture proof", "Docker packaging; difficulty predictor", "Research paper (IEEE format), final report"], 7.05, 2.25, 5.4, 4.0, 17);

// ================================================================ 15b. expectations met and exceeded
s = content("Review 2 expectations: met, and where we go further", "Close");
const expRows = [
  ["System requirements", "Functional and non-functional", "12 FR + 10 NFR, 7 constraints, 7 assumptions, traced to 10 papers"],
  ["Architecture", "Architectural diagram", "Layered architecture + deployment diagram"],
  ["Design principles", "More than 2 patterns / UX / APIs; UML", "7 patterns, 10 principles, web + library + OS APIs, 9 UML diagrams"],
  ["Detailed design", "Algorithms, pseudocode with I/O", "Candidates for 10 modules; 8 algorithms with I/O; maths model"],
  ["Tools", "UML tool, IDE, LaTeX", "PlantUML, pytest, ruff, LaTeX report + paper draft"],
  ["Implementation", "50-60% of the design, module tests", "80% built, 236 tests, 82% coverage, live on real models"],
  ["Beyond the rubric", "\u2013", "Real results on 7,000 logged model answers; keeps the guarantee where both base papers' rules break it"],
];
s.addTable([[hdr("Expectation"), hdr("Asked for"), hdr("What we show")], ...expRows.map((r, i) => r.map((t, k) => ({ text: t, options: (k === 2 || i === expRows.length - 1) ? { bold: k === 2, color: k === 2 ? H.accent1 : H.dk1 } : {} })))],
  { x: 0.6, y: 1.35, w: 12.1, colW: [2.4, 3.5, 6.2], fontSize: 13, color: C.text1, border: { type: "solid", pt: 0.5, color: H.accent6 }, rowH: 0.6 });
s.addNotes("Use this as the closing summary: every Review 2 expectation is met, and implementation is at 80% against 50-60% asked. The report's appendix maps each rubric row to a section.");

// ================================================================ 16. questions
s = pres.addSlide({ masterName: "DARK", sectionTitle: "Close" });
s.addText("Questions", { placeholder: "title" });
s.addText("SIH26117: the same problem statement, built in depth. Report, diagrams, code and logs are in the project repository.", { placeholder: "body" });

(async () => {
  await pres.writeFile({ fileName: OUT });
  if (THEME_JS) {
    const { applyTheme } = require(THEME_JS);
    await applyTheme(OUT, THEME);
  }
  console.log("wrote", path.relative(ROOT, OUT));
})();
