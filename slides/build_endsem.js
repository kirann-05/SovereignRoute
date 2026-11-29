// Build the end-semester final review deck. It presents the finished project and follows the order of the final report.
//   cd slides && npm ci && cd ..                           (once; pptxgenjs pinned in slides/package-lock.json)
//   uv run --with matplotlib python slides/make_charts.py   (the two result charts)
//   node slides/build_endsem.js
// Numbers come from report/generated/macros.tex (written by scripts/gen_report_tables.py); the two result charts
// are drawn by slides/make_charts.py from the same files (run it first).
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");

const ROOT = path.resolve(__dirname, "..");
const FIG = (n) => path.join(ROOT, "report_final", "images", n);
const OUT = path.join(ROOT, "slides", "SovereignRoute_EndSem.pptx");
const ANALYSIS = (n) => path.join(ROOT, "runs", "main", "analysis", n);
const readJSON = (n) => JSON.parse(fs.readFileSync(ANALYSIS(n), "utf8"));
const readJSONL = (n) => fs.readFileSync(ANALYSIS(n), "utf8").split("\n").filter(Boolean).map((l) => JSON.parse(l));
const { execSync } = require("child_process");
// Test count from the suite itself, so the slide cannot go stale.
const TESTS = execSync("uv run pytest --collect-only -q", { cwd: ROOT, encoding: "utf8" }).match(/(\d+) tests? collected/)[1];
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

// ---------------------------------------------------------------- design tokens
// One ink, two greys, one accent. The accent marks the single thing to look at on a slide, never decoration.
// Tables are rules only (no fills or borders around cells); no cards, pills or accent bars.
const THEME = {
  name: "SovereignRoute",
  headFontFace: "Georgia",
  bodyFontFace: "Arial",
  colors: {
    dk1: "16181D", lt1: "FFFFFF", dk2: "16181D", lt2: "F4F4F2",
    accent1: "B8420F", accent2: "5C636E", accent3: "9AA0A8", accent4: "D9DBDE",
    accent5: "FBEDE6", accent6: "E9EAEC", hlink: "B8420F", folHlink: "5C636E",
  },
};
const INK = "16181D", MUTED = "5C636E", FAINT = "9AA0A8", RULE = "D9DBDE", ACCENT = "B8420F", TINT = "FBEDE6", PAPER = "FFFFFF";
const HEAD = "Georgia", SANS = "Arial", MONO = "Courier New";
const L = 0.75, W = 11.83; // left margin and content width, inches

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5 in
pres.theme = { headFontFace: HEAD, bodyFontFace: SANS };
pres.title = "SovereignRoute: End-Semester Final Review";
pres.author = "Kiran Patil, Udita Banchhode, Laxmi Bankadamani, Pramod";

pres.defineSlideMaster({
  title: "CLOSING",
  background: { color: INK },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: L, y: 0.75, w: W, h: 1.0, fontFace: HEAD, fontSize: 40, color: PAPER, valign: "top", align: "left", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: PAPER },
  margin: [0.5, 0.75, 0.7, 0.75],
  slideNumber: { x: 11.98, y: 7.02, w: 0.6, h: 0.25, fontFace: SANS, fontSize: 10, color: MUTED, align: "right", margin: 0 },
  objects: [
    { text: { text: "SovereignRoute  Team 93", options: { x: L, y: 7.02, w: 6, h: 0.25, fontFace: SANS, fontSize: 10, color: MUTED, margin: 0 } } },
    { placeholder: { options: { name: "title", type: "title", x: L, y: 0.42, w: W, h: 1.0, fontFace: HEAD, fontSize: 28, color: INK, valign: "top", align: "left", margin: 0 }, text: "" } },
  ],
});

// ---------------------------------------------------------------- helpers
function content(title, section) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(title, { placeholder: "title" });
  return s;
}
function text(s, t, x, y, w, h, o) {
  s.addText(t, Object.assign({ x, y, w, h, fontFace: SANS, fontSize: 15, color: INK, valign: "top", align: "left", margin: 0, isTextBox: true }, o || {}));
}
const label = (s, t, x, y, w, o) => text(s, t, x, y, w, 0.35, Object.assign({ fontSize: 14, bold: true, color: MUTED }, o || {}));
// Plain stacked paragraphs. Spacing does the work of bullets.
function paras(s, items, x, y, w, h, o) {
  const opt = o || {};
  s.addText(items.map((t, i) => ({ text: t, options: { breakLine: i < items.length - 1 } })),
    { x, y, w, h, fontFace: opt.face || SANS, fontSize: opt.fontSize || 16, color: opt.color || INK, valign: "top", margin: 0, paraSpaceAfter: opt.gap || 14, isTextBox: true });
}
function rule(s, x, y, w, color, pt) {
  s.addShape(pres.shapes.LINE, { x, y, w, h: 0, line: { color: color || RULE, width: pt || 0.75 } });
}
// A large number with a short plain label.
function figure(s, x, y, w, big, caption, color, size) {
  text(s, big, x, y, w, 0.85, { fontFace: HEAD, fontSize: size || 44, color: color || INK, valign: "bottom" });
  text(s, caption, x, y + 0.98, w, 0.85, { fontSize: 14, color: MUTED });
}
// Rules-only table. rows: arrays of strings or {text, options}. highlight: row index to tint.
function table(s, header, rows, o) {
  const none = { type: "none" };
  const line = (color, pt) => ({ type: "solid", pt, color });
  const head = header.map((t) => ({ text: t, options: { bold: true, color: MUTED, fontSize: Math.max(11, o.fontSize - 2), valign: "bottom", border: [none, none, line(INK, 1.25), none] } }));
  const body = rows.map((r, i) => r.map((c, k) => {
    const cell = typeof c === "string" ? { text: c, options: {} } : { text: c.text, options: Object.assign({}, c.options) };
    if (k === 0 && o.boldFirst) cell.options.bold = true;
    if (o.highlight === i) { cell.options.fill = { color: TINT }; cell.options.bold = true; }
    cell.options.border = [none, none, line(RULE, 0.75), none];
    return cell;
  }));
  s.addTable([head, ...body], { x: o.x, y: o.y, w: o.w, colW: o.colW, rowH: o.rowH, fontFace: SANS, fontSize: o.fontSize, color: INK, valign: "middle", margin: [0.04, 0.08, 0.04, 0.08] });
}
// A node in a flow diagram.
function node(s, x, y, w, h, title, sub, strong) {
  s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { color: PAPER }, line: { color: strong ? ACCENT : INK, width: strong ? 2 : 1 } });
  s.addText([{ text: title, options: { bold: true, fontSize: 15, breakLine: !!sub } }].concat(sub ? [{ text: sub, options: { fontSize: 12, color: MUTED } }] : []),
    { x: x + 0.08, y, w: w - 0.16, h, fontFace: SANS, color: INK, align: "center", valign: "middle", margin: 0, isTextBox: true });
}
function arrow(s, x1, y1, x2, y2) {
  s.addShape(pres.shapes.LINE, { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1), flipV: y2 < y1, line: { color: INK, width: 1.25, endArrowType: "triangle" } });
}

// Shared data
const cmp = JSON.parse(fs.readFileSync(ANALYSIS("comparison.json"), "utf8"));
const pct1 = (x) => (Math.round(1000 * x + 1e-6) / 10).toFixed(1);
const tg = cmp.targets.filter((r) => r.large === "L_4bit");
const at = (a) => tg.find((r) => Math.abs(r.alpha - a) < 1e-9);
const t25 = at(0.25), t15 = at(0.15);
const l25 = readJSON("live_eval.json"), l15 = readJSON("live_eval_alpha015.json");
const SLIDEFIG = (n) => path.join(ROOT, "slides", "figures", n);

// A diagram from the report, large, with a short reading guide beside it.
function diagram(title, section, file, points, imgW) {
  const s = content(title, section);
  const w = imgW || 8.3;
  s.addImage(fit(FIG(file), L, 1.55, w, 5.3));
  const x = L + w + 0.35, tw = 13.333 - 0.65 - x;
  points.forEach(([h, b], i) => {
    label(s, h, x, 1.8 + i * 1.5, tw, { color: INK, fontSize: 15 });
    text(s, b, x, 2.2 + i * 1.5, tw, 1.05, { fontSize: 14, color: MUTED });
  });
  return s;
}
// ================================================================ title (the department's standard first page)
pres.addSection({ title: "Opening" });
let s = pres.addSlide({ sectionTitle: "Opening" });
s.background = { color: PAPER };
s.addImage(fit(path.join(ROOT, "slides", "figures", "kle_tech_logo.png"), 4.3, 0.3, 4.73, 1.1));
text(s, "7th Semester Senior Design Project: End-Semester Final Review", 0.6, 1.55, 12.13, 0.4, { fontSize: 16, color: MUTED, align: "center" });
text(s, "SovereignRoute: Calibrated Model Escalation for Sovereign On-Premise Serving of Open-Weight Language Models", 1.3, 2.05, 10.73, 1.55, { fontFace: HEAD, fontSize: 34, align: "center", valign: "middle" });
s.addText([{ text: "Project Guide: ", options: { color: MUTED } }, { text: "Nirmala Patil", options: { bold: true, color: INK } }, { text: "          Team ", options: { color: MUTED } }, { text: "93", options: { bold: true, color: INK } }],
  { x: 0.6, y: 3.8, w: 12.13, h: 0.5, fontFace: SANS, fontSize: 19, align: "center", margin: 0, isTextBox: true });
const team = [["Laxmi Bankadamani", "01FE23BCS146"], ["Udita Banchhode", "01FE23BCS095"], ["Kiran Patil", "01FE24BCI407"], ["Pramod", "01FE21BCS056"]];
table(s, ["Name", "USN"], team, { x: 3.17, y: 4.6, w: 7.0, colW: [4.4, 2.6], rowH: 0.44, fontSize: 17 });
s.addNotes("This presentation covers the finished project.");

s = content("What this presentation covers", "Opening");
table(s, ["Part", "The question it answers"], [
  ["1  The problem", "What is being solved, and why is it hard?"],
  ["2  Background and requirements", "What is already known, and what must the system do?"],
  ["3  Design", "How are its parts organised, and why were they chosen?"],
  ["4  Implementation", "What was built, and who built what?"],
  ["5  Testing", "How do we know the software works?"],
  ["6  Results", "What did we measure, including what did not work?"],
  ["7  Conclusion", "What can we honestly claim, and what comes next?"],
], { x: L, y: 1.75, w: W, colW: [4.2, 7.63], rowH: 0.6, fontSize: 18, boldFirst: true });

// ================================================================ the problem
pres.addSection({ title: "The problem" });
s = content("Some organisations cannot send their questions outside", "The problem");
text(s, "A refinery may hold plant data, internal documents and operating procedures that must never leave the site. So the language models have to run on the organisation’s own computer.", L, 1.75, W, 0.9, { fontFace: HEAD, fontSize: 21 });
table(s, ["On one computer", "Good at", "Weak at"], [
  ["A small model", "Answers quickly and needs little memory", "Makes more mistakes"],
  ["A large model", "Makes fewer mistakes", "Slower, and needs much more memory"],
], { x: L, y: 3.15, w: W, colW: [3.1, 4.5, 4.23], rowH: 0.65, fontSize: 17, boldFirst: true });
text(s, "SovereignRoute: the small model answers first. If it is sure enough, its answer is kept. If not, the large model answers. The hard part is deciding what “sure enough” means.", L, 5.6, W, 0.9, { fontSize: 17, color: ACCENT });

// ================================================================ goals and what was built
s = content("What we built for each goal of the project", "The problem");
table(s, ["Goal", "What we built"], [
  ["Sovereign, on-premise", "Models load offline, the service listens only on this machine, and a monitor checks for outside connections"],
  ["Open-weight models", "Llama 3.2 3B and Llama 3.1 8B, at full and reduced precision, pinned by revision"],
  ["Calibrated escalation", "A published certified rule decides when the large model is asked"],
  ["Agent workflow", "LangGraph: classify, answer, verify, escalate, finalize, with a record of each step"],
  ["Browser workbench", "Ask, demo questions, evaluation, results, and policy and privacy pages"],
], { x: L, y: 1.75, w: W, colW: [3.1, 8.73], rowH: 0.74, fontSize: 16, boldFirst: true });
text(s, "Outside this project’s scope, and left as future work: document retrieval, document and image input, and agents that use many tools.", L, 6.3, W, 0.5, { fontSize: 15, color: ACCENT });

// ================================================================ how it works, with two real questions
s = content("One line decides which model answers", "The problem");
node(s, 0.75, 1.85, 1.9, 0.95, "Question", "four options");
node(s, 3.25, 1.85, 2.2, 0.95, "Small model", "Llama 3B answers");
node(s, 6.05, 1.85, 2.4, 0.95, "Score above the line?", "set on practice questions", true);
node(s, 10.15, 1.3, 2.4, 0.85, "Keep the answer", "large model not asked");
node(s, 10.15, 2.55, 2.4, 0.85, "Ask the large model", "Llama 8B answers");
arrow(s, 2.65, 2.33, 3.25, 2.33); arrow(s, 5.45, 2.33, 6.05, 2.33);
arrow(s, 8.45, 2.1, 10.15, 1.72); arrow(s, 8.45, 2.55, 10.15, 2.97);
text(s, "yes", 9.05, 1.5, 0.5, 0.3, { fontSize: 13, color: MUTED }); text(s, "no", 9.05, 2.95, 0.5, 0.3, { fontSize: 13, color: MUTED });
label(s, "Two real runs", L, 3.5, 4);
table(s, ["Question asked", "Small model’s score", "Line", "What happened"], [
  ["What is the capital of Australia?", "99.97%", "65% (earlier 25% setting)", "Kept. The answer was Canberra."],
  ["A particle’s kinetic energy is doubled. By what factor does its momentum change?", "47%", "86% (final system)", "Passed on. Both models chose 2; the correct answer is √2."],
], { x: L, y: 3.9, w: W, colW: [4.4, 1.9, 2.15, 3.38], rowH: 0.72, fontSize: 14 });
text(s, "Asking the large model does not make an answer certainly right. The error limit covers only the answers the small model keeps.", L, 6.45, W, 0.4, { fontSize: 15, color: ACCENT });
s.addNotes("Use this slide to explain the whole idea before any detail. The Australia run used the earlier 25% setting (line 0.6478); the physics run used the final 15% setting.");

// ================================================================ problem
s = content("A line guessed by hand is not enough: the model is over-sure", "The problem");
text(s, `Llama 3.2 3B (4-bit) on ${macros.realN} real MMLU questions`, L, 1.7, W, 0.35, { fontSize: 15, color: MUTED });
const conf = 100 * parseFloat(macros.realMeanConfidence), acc = parseFloat(macros.realAccuracy);
[["How sure it was, on average", conf, FAINT], ["How often it was right", acc, ACCENT]].forEach(([name, v, col], i) => {
  const y = 2.3 + i * 1.05;
  text(s, name, L, y, 3.3, 0.7, { fontSize: 17, valign: "middle" });
  s.addShape(pres.shapes.RECTANGLE, { x: 4.15, y: y + 0.07, w: 7.0 * (v / 100), h: 0.56, fill: { color: col }, line: { color: col } });
  text(s, `${v.toFixed(1)}%`, 4.3 + 7.0 * (v / 100), y, 1.4, 0.7, { fontFace: HEAD, fontSize: 24, valign: "middle" });
});
paras(s, [
  "A cascade asks the small model first, and the large one only when the small one is unsure. “Unsure” is often a confidence cut-off tuned by hand.",
  "We use a published certified rule, Learn-then-Test (2021): with probability at least 1 − δ, the error among kept answers is at most α. This holds when new questions are like the calibration questions and the model is unchanged.",
], L, 4.75, W, 1.9, { fontSize: 16, gap: 14 });
s.addNotes("Numbers are from our own logs of the 3B 4-bit model. The average confidence is the mean of the top answer probability.");

s = content("Five objectives", "The problem");
table(s, ["", "Objective"], [
  ["O1", "Run a small and a large open-weight model on one machine behind one web interface, passing questions on by a stated rule."],
  ["O2", "Set the rule’s line with Learn-then-Test, whose guarantee allows for having only a limited number of practice questions."],
  ["O3", "Measure what happens to the guarantee under compression or a new subject, and find how many new labels restore it."],
  ["O4", "Show, with a check that can be repeated, that the service does not connect to any other machine."],
  ["O5", "Provide a browser page, an evaluation tool and automated tests, and compare with published methods."],
], { x: L, y: 1.75, w: W, colW: [0.8, 11.03], rowH: 0.85, fontSize: 17, boldFirst: true });

// ================================================================ background and requirements
pres.addSection({ title: "Background and requirements" });
s = content("Published work covers the method; we ask which shortcuts to trust", "Background and requirements");
table(s, ["Work", "What it does", "What it leaves open"], [
  ["UCCI", "Calibrated cascade routing", "One task and domain; no compression or change of domain"],
  ["Conformal Cascade", "Cascade with a coverage guarantee", "Assumes test data like calibration data"],
  ["RACER; RouteNLP", "Risk-controlled and conformal routing", "Assume calibration matches deployment, or need monitoring"],
  ["Jung et al.; Calibrate-Then-Delegate", "Cascades with statistical certificates", "No study of compressed models; one is built for safety monitoring"],
  ["Zellinger and Thomson", "Controlled risk; effect of 50 to 100 labels", "No certified bound; no change of domain"],
  ["Dekoninck et al.; RouterBench", "Theory of routing; a routing benchmark", "Hosted models, not small local ones"],
  ["Proskurina et al.; Cacioli", "Compression changes a model’s confidence", "No routing or cascade"],
  ["DS-CP", "Guarantee under a change of domain", "Not applied to cascades"],
  ["Salem et al. (2026)", "Error control at 16, 8 and 4 bits; labels after a domain change", "No cascade; each precision calibrated separately"],
], { x: L, y: 1.6, w: W, colW: [3.25, 3.9, 4.68], rowH: 0.45, fontSize: 12.5, boldFirst: true });
text(s, "Our question: which checks can be trusted before a compressed model goes into service? Advice to recalibrate, and the number of labels a new domain needs, are already published.", L, 6.48, W, 0.48, { fontSize: 14, color: ACCENT });
s.addNotes("Be exact. Learn-then-Test is from 2021. Certified thresholds in a cascade are published (Trust or Escalate, ICLR 2025). Salem et al. calibrate at each precision and find a domain change needs at least 50 new labels. Our searches, not exhaustive, found no earlier test of the DoC or ATC accuracy estimators on compressed models.");

s = content("12 functional requirements, each linked to a module", "Background and requirements");
table(s, ["ID", "The system must", "Module"], [
  ["FR-1", "Answer a four-option question over the web: answer, model used, confidence, time", "M1, M2"],
  ["FR-2", "Ask the small model first, and the large one only when the rule says so", "M2, M4"],
  ["FR-3", "Decide with a confidence score and a threshold, with a choice of setting method", "M3"],
  ["FR-4", "Set the rule from labelled answers of the deployed model and record how", "M3"],
  ["FR-5", "Report the rule in force and whether it is calibrated", "M1"],
  ["FR-6", "Run with real local models or a predictable stand-in", "M4"],
  ["FR-7", "Collect labelled answers offline, and resume after an interruption", "M6"],
  ["FR-8", "Measure how compression or a new subject weakens the guarantee", "M6"],
  ["FR-9", "Make the same decision as a workflow that records each step", "M5"],
  ["FR-10", "Detect any connection to another machine", "M7"],
  ["FR-11", "Evaluate the running service: accuracy, escalation, response times", "M8"],
  ["FR-12", "Check that a model file is complete and unchanged", "M6"],
], { x: L, y: 1.5, w: W, colW: [0.95, 9.6, 1.28], rowH: 0.385, fontSize: 13, boldFirst: true });
text(s, "Each requirement is also linked to an automated test or a recorded live run (report, Chapter 2).", L, 6.6, W, 0.3, { fontSize: 12, color: MUTED });

s = content("10 non-functional requirements with checkable targets", "Background and requirements");
table(s, ["ID", "Quality", "Target"], [
  ["NFR-1", "Statistical reliability", "On like-for-like questions, the rule misses its limit in at most a share δ of calibrations"],
  ["NFR-2", "Sovereignty", "No connection to another machine while answering"],
  ["NFR-3", "Performance", "Small model under 1 s with its examples cached (0.16 s measured)"],
  ["NFR-4", "Operational reliability", "No finished record lost; if the limit cannot be met, everything is passed on"],
  ["NFR-5", "Maintainability", "Clean lint; line coverage at least 80% overall and 95% for the service"],
  ["NFR-6", "Portability", "Apple Silicon with 16 GB; the stand-in mode runs anywhere"],
  ["NFR-7", "Reproducibility", "Software, tools and models pinned; seeds fixed"],
  ["NFR-8", "Security and privacy", "Request sizes limited; no secrets in code; questions not logged"],
  ["NFR-9", "Usability", "Self-documenting interface, plain errors, help for every command"],
  ["NFR-10", "Scalability within limits", "One machine and one request at a time per model, stated openly"],
], { x: L, y: 1.6, w: W, colW: [1.05, 2.65, 8.13], rowH: 0.46, fontSize: 13, boldFirst: true });

s = content("Constraints we worked within, and assumptions we made", "Background and requirements");
label(s, "Constraints", L, 1.75, 5.6);
paras(s, ["One fanless MacBook Air (M5), 16 GB shared memory, about 12.7 GB usable by the models", "Open-weight models only: Llama 3.2 3B and Llama 3.1 8B", "No outside connection while answering", "About six weeks, with fixed review dates", "No retrieval, image input or many-tool agents", "No GPU server", "Python 3.12 with uv; models run on MLX"], L, 2.2, 5.5, 4.6, { fontSize: 15, gap: 14 });
label(s, "Assumptions", 6.95, 1.75, 5.6);
paras(s, ["Four-option multiple-choice questions", "Calibration answers come from the model exactly as deployed, on questions like those it will see", "Correct answers to calibration questions are known", "Light load: one user at a time; others queue", "Model files are trusted once their checksum matches", "The same worked examples are used in calibration and service", "The machine itself is trusted"], 6.95, 2.2, 5.6, 4.6, { fontSize: 15, gap: 14 });

diagram("Who uses the system, and for what", "Background and requirements", "01_use_cases.png", [["Client", "A person or program that asks questions."], ["Operator", "Collects logs, sets the rule, evaluates the service."], ["Auditor", "Checks the rule in force and that nothing leaves the machine."]]);

// ================================================================ design
pres.addSection({ title: "Design" });
// ================================================================ architecture
s = content("The live service and the offline study are kept apart", "Design");
s.addImage(fit(FIG("02_architecture.png"), L, 1.45, 7.7, 5.4));
[["Serving path", "Web interface, cascade or workflow, the rule, and two model backends."], ["Study path", "Collect logs, analyse, calibrate, then write the rule the service loads."], ["One direction", "Layers point downward only. The study never imports the service."]].forEach(([h, b], i) => {
  label(s, h, 8.9, 1.9 + i * 1.45, 3.65, { color: INK, fontSize: 16 });
  text(s, b, 8.9, 2.3 + i * 1.45, 3.65, 0.9, { fontSize: 15, color: MUTED });
});

s = content("Ten modules, each with one job", "Design");
table(s, ["ID", "Module", "What it does"], [
  ["M1", "API facade", "Receives and checks web requests"], ["M2", "Cascade router", "Asks the small model, applies the rule, asks the large model if needed"],
  ["M3", "Policy and calibration", "Holds the rule and sets it from labelled logs"], ["M4", "Model backends", "One interface for real and stand-in models"],
  ["M5", "Agent workflow", "The same decision as a LangGraph workflow with a trace"], ["M6", "Study pipeline", "Collects logs and runs the analyses"],
  ["M7", "Sovereignty monitor", "Lists the service’s network connections"], ["M8", "Evaluation harness", "Scores the running service from outside"],
  ["M9", "Packaging", "Docker files; the container uses stand-in models"], ["M10", "Difficulty predictor", "Trained as an extra signal; it did not beat the simple score, so it is not used"],
], { x: L, y: 1.55, w: W, colW: [0.8, 2.75, 8.28], rowH: 0.47, fontSize: 14, boldFirst: true });

diagram("Everything needed to answer a question runs on one laptop", "Design", "09_deployment.png", [["On the laptop", "The service, both models and the monitor."], ["Setup only", "Model files are downloaded once and checked."], ["Code only", "Source code is published; model files are never uploaded."]]);

// ================================================================ design principles
s = content("Eight design principles, each with something you can check", "Design");
table(s, ["Principle", "Meaning here", "Evidence"], [
  ["Separation of concerns", "Interface, logic, infrastructure and offline study are separate layers", "The study imports nothing from the service"],
  ["Single responsibility", "Each module has one reason to change", "Router, rule, model backends and monitor are in separate files"],
  ["Open / closed", "New rules or models added without editing callers", "Bonferroni rule added as one class"],
  ["Dependency inversion", "High-level code receives its collaborators", "Every service test runs on the mock"],
  ["Fail-safe defaults", "When in doubt, escalate or refuse", "Uncertifiable target escalates everything"],
  ["Explicit contracts", "Every message has a validated shape", "Pydantic models; generated OpenAPI; 422 on bad input"],
  ["Reproducibility", "Anything affecting a result is pinned", "Lock files, model revisions, seeds, run manifests"],
  ["Sovereignty by design", "Nothing needs the network at run time", "Offline loading; loopback only; monitor report"],
], { x: L, y: 1.65, w: W, colW: [2.65, 4.5, 4.68], rowH: 0.51, fontSize: 13, boldFirst: true });
text(s, "The report (Section 3.7) lists ten principles and compares technology choices with weighted decision matrices.", L, 6.5, W, 0.35, { fontSize: 13, color: MUTED });

// ================================================================ patterns
s = content("Seven design patterns, drawn in UML", "Design");
table(s, ["Pattern", "Where"], [["Strategy", "rules, engines"], ["Adapter", "EngineBackend"], ["Factory", "create_backends"], ["Facade", "create_app"], ["Repository", "PolicyRepository"], ["Injection", "app, collector"], ["State machine", "LangGraph workflow"]].map(([a, b]) => [a, { text: b, options: { fontFace: MONO, fontSize: 13 } }]),
  { x: L, y: 1.65, w: 4.4, colW: [1.8, 2.6], rowH: 0.48, fontSize: 15, boldFirst: true });
text(s, "A real failure added one more: thread confinement, with one thread for each model.", L, 5.75, 4.4, 0.8, { fontSize: 14, color: MUTED });
s.addImage(fit(FIG("03_class_backend.png"), 5.5, 1.45, 7.1, 5.4));

diagram("The method that sets the line can be swapped", "Design", "04_class_policy.png", [["Strategy", "Each threshold method has the same interface."], ["Repository", "The saved rule is loaded without the service knowing its file format."], ["Safe default", "If no line can be certified, every question is passed on."]]);

diagram("The agent workflow records every step it takes", "Design", "07_state_workflow.png", [["Five steps", "Classify, answer with the small model, verify, escalate if needed, finalize."], ["One branch", "The large model runs only when the rule defers."], ["Same decision", "A test checks it agrees with the plain cascade."]], 5.6);

// ================================================================ API structure
s = content("Four web endpoints, and no remote calls while running", "Design");
table(s, ["Endpoint", "Returns"], [["GET /health", "Status, models, calibrated?"], ["GET /policy", "Rule, threshold, α, δ, provenance"], ["POST /answer", "Answer, tier, confidence, escalated, latency"], ["POST /agent/run", "Same, plus the workflow trace"]].map(([a, b]) => [{ text: a, options: { fontFace: MONO, fontSize: 12.5 } }, b]),
  { x: L, y: 1.65, w: 6.0, colW: [2.15, 3.85], rowH: 0.5, fontSize: 13 });
[["Checked input", "Pydantic models, documented at /docs. 400 for an unknown subject, 422 for a malformed request."], ["Libraries", "MLX and mlx-lm (models), LangGraph (workflow), SciPy and scikit-learn (statistics)."], ["Operating system", "lsof and sockets for the monitor; one thread per model."], ["Remote", "None at run time. Command-line tools handle collection, calibration and evaluation."]].forEach(([h, b], i) => {
  const y = 4.4 + i * 0.6;
  text(s, h, L, y, 1.7, 0.55, { fontSize: 13, bold: true });
  text(s, b, L + 1.75, y, 4.25, 0.55, { fontSize: 13, color: MUTED });
});
s.addImage(fit(FIG("06_sequence_answer.png"), 7.0, 1.45, 5.6, 5.4));
s.addNotes("The rubric asks for the structure of APIs: web, library and operating-system APIs. The UML sequence diagram on the right shows one /answer request end to end.");

// ================================================================ decisions
s = content("Six technology choices, each scored against alternatives", "Design");
table(s, ["Decision", "Chosen", "Score of 5", "Why"], [["Inference engine", "MLX", "4.40", "Fastest on this GPU; exact answer probabilities"], ["Deferral rule", "Learn-then-Test", "4.15", "Its guarantee is a proven bound"], ["Web framework", "FastAPI", "4.45", "Validation and generated documentation"], ["Workflow", "LangGraph", "4.25", "Traceable steps (narrow win, plain baseline kept)"], ["Log format", "JSON Lines", "4.35", "Crash-safe append, readable"], ["Sovereignty check", "lsof; capture planned", "3.70", "Regular checks now; packet capture still to do"]],
  { x: L, y: 1.65, w: W, colW: [2.5, 2.6, 1.35, 5.38], rowH: 0.64, fontSize: 16, boldFirst: true });
text(s, "Criteria: performance, scalability, reliability, maintainability, sovereignty fit. Weighted scores; an equal-weight column tests how much the weights matter (report, Section 3.7).", L, 6.3, W, 0.55, { fontSize: 13, color: MUTED });

// ================================================================ algorithm
s = content("Learn-then-Test sets the line, or keeps nothing at all", "Design");
label(s, "Pseudocode", L, 1.65, 5.4);
s.addShape(pres.shapes.RECTANGLE, { x: L, y: 2.05, w: 5.55, h: 3.95, fill: { color: "F4F4F2" }, line: { color: "F4F4F2" } });
paras(s, ["Input:  scores s, correctness c, α, δ,", "        grid θ1 < … < θm fixed in advance", "Output: threshold θ (or ∞: accept nothing)", "θ = ∞", "for j = m down to 1:", "    n = answers kept at θj", "    e = wrong answers among them", "    if n = 0 or P[Bin(n, α) ≤ e] > δ:  stop", "    θ = θj", "return θ"], L + 0.2, 2.25, 5.25, 3.6, { fontSize: 13, gap: 6, face: MONO });
table(s, ["Job", "Options considered", "Chosen"], [
  ["Threshold rule", "fixed; plug-in; Platt scaling; isotonic (UCCI); conformal set (Conformal Cascade); Learn-then-Test", "Learn-then-Test"],
  ["Confidence signal", "top probability; margin; entropy; token log-prob; sample agreement; learned predictor", "Top probability"],
  ["Routing", "preference router; verifier cascade; calibrated cascade", "Calibrated cascade"],
  ["Connection check", "socket polling; packet capture; firewall", "Polling (capture planned)"],
  ["Sampling, grid", "random / stratified / nested; grid from pilot", "Nested; pilot grid"],
], { x: 6.65, y: 1.7, w: 5.93, colW: [1.45, 3.0, 1.48], rowH: 0.74, fontSize: 12, boldFirst: true });
text(s, "Among the options compared, it was chosen because its guarantee is a proven bound, using an exact binomial test that fails safe. Report Section 5.5 gives the mathematics and the core algorithms.", L, 6.3, W, 0.55, { fontSize: 13, color: MUTED });

diagram("How the line is set before the service starts", "Design", "08_sequence_calibration.png", [["Input", "Saved answers of the deployed model on labelled questions."], ["Test", "Thresholds are checked from the most cautious downwards."], ["Output", "A rule file with a record of the exact model it was set on."]], 8.9);

// ================================================================ implementation
pres.addSection({ title: "Implementation" });
s = content(`All ten modules are built, and ${TESTS} tests pass`, "Implementation");
table(s, ["Code folder", "What it contains", "Owner"], [
  ["orchestration/", "FastAPI service, the rule, the router, the workflow, the workbench page", "Udita, Kiran"],
  ["study/", "Collection, confidence scores, calibration methods, analysis, comparisons", "Kiran"],
  ["evaluation/", "Evaluation harness and live-run summaries with confidence intervals", "Laxmi"],
  ["sovereignty/", "The monitor of network connections", "Laxmi"],
  ["scripts/", "Live evaluation, stress test, pre-demo check, model pinning, builders", "Kiran"],
  ["Packaging", "Docker files", "Udita"],
], { x: L, y: 1.65, w: W, colW: [2.4, 7.5, 1.93], rowH: 0.52, fontSize: 15, boldFirst: true });
label(s, "Individual contributions", L, 5.45, W);
[["Kiran Patil", "Routing, calibration, study, comparisons, deployment, live and stress tests"], ["Udita Banchhode", "Orchestration interface and Docker packaging"], ["Laxmi Bankadamani", "Evaluation harness, task taxonomy, sovereignty monitor"], ["Pramod", "Presentation slides and project documentation"]].forEach(([n, d], i) => {
  const x = L + i * 3.0;
  text(s, n, x, 5.85, 2.75, 0.3, { fontSize: 14, bold: true });
  text(s, d, x, 6.2, 2.75, 0.7, { fontSize: 12, color: MUTED });
});

s = content("Collect once, then replay offline: how we measured", "Implementation");
table(s, ["Item", "What we used"], [
  ["Models", "Llama 3.2 3B and Llama 3.1 8B at several precisions; Qwen 2B in the compression tests"],
  ["In the live service", "3B and 8B in 4-bit form, both held in memory, run with Apple’s MLX"],
  ["Questions", `MMLU (${macros.realN} for the 3B 4-bit model) and ARC-Challenge (1,165 live)`],
  ["What is saved", "The probability each model gave to each of the four options"],
  ["Guarantee tests", `Allowed chance of failure δ = 0.10; ${macros.realDraws} repeated trials for the main test`],
  ["Splits", "A new split every trial: some earlier figures from one fixed split depended on that split. This change was made after seeing them"],
  ["Compression tests", "Success rules written down before the new comparisons"],
], { x: L, y: 1.65, w: W, colW: [2.75, 9.08], rowH: 0.57, fontSize: 15, boldFirst: true });
text(s, "Marking, confidence scores, thresholds and shift tests run on the saved logs, so they can be repeated without running a model.", L, 6.45, W, 0.4, { fontSize: 14, color: ACCENT });

s = content("The workbench shows which model answered, and why", "Implementation");
s.addImage(fit(SLIDEFIG("ui_ask.png"), L, 1.45, 8.55, 5.4));
[["On screen", "A physics question in agent mode, with both models’ scores and the workflow steps."], ["Decision", "The 3B model was 47% sure, under the 86% line, so the 8B answered."], ["Honest result", "The answer is still wrong. Passing a question on does not guarantee a right answer."]].forEach(([h, b], i) => {
  label(s, h, 9.55, 1.8 + i * 1.6, 3.05, { color: i === 2 ? ACCENT : INK, fontSize: 15 });
  text(s, b, 9.55, 2.2 + i * 1.6, 3.05, 1.15, { fontSize: 14, color: MUTED });
});

s = content("The Evaluate page scores a live run against the answer key", "Implementation");
s.addImage(fit(SLIDEFIG("ui_evaluate.png"), L, 1.45, 8.55, 5.4));
[["Unseen questions", "Sent to the running service one by one."], ["Scored live", "Accuracy, escalation and kept-answer error update as answers arrive."], ["Other pages", "Demo questions, Results, and Policy and privacy."]].forEach(([h, b], i) => {
  label(s, h, 9.55, 1.8 + i * 1.6, 3.05, { color: INK, fontSize: 15 });
  text(s, b, 9.55, 2.2 + i * 1.6, 3.05, 1.15, { fontSize: 14, color: MUTED });
});

// ================================================================ sovereignty
const polls = [l25, l15, readJSON("live_arc_alpha015.json"), readJSON("live_mmlu500_alpha015.json")].reduce((a, r) => a + r.egress.polls, 0);
s = content(`No outside connection was seen in ${polls.toLocaleString()} checks`, "Implementation");
s.addImage(fit(path.join(ROOT, "slides", "figures", "ui_policy.png"), 0.5, 1.45, 7.4, 5.4));
paras(s, ["Models load with network access off", "The service listens on this machine only", "The page loads nothing from the internet", "Incoming requests are listed apart from outgoing connections"], 8.35, 1.85, 4.2, 3.0, { fontSize: 17, gap: 18 });
label(s, "Limit of this check", 8.35, 4.9, 4.2, { color: ACCENT });
text(s, "The monitor looks at intervals, so a very short connection could be missed. A packet capture is planned and not yet done.", 8.35, 5.3, 4.2, 1.2, { fontSize: 15 });

// ================================================================ testing
pres.addSection({ title: "Testing" });
s = content("What the automated tests check", "Testing");
table(s, ["Area", "What is checked"], [
  ["Threshold methods", "Over repeated draws, the certified method misses its limit no more often than allowed"],
  ["Rule, router, workflow", "The large model is asked exactly when the rule says so; the workflow agrees with the router"],
  ["Web interface", "Request and reply formats, error cases, demo questions, results, sovereignty check"],
  ["Collection and datasets", "Interrupted runs resume without losing records; the dataset loader and checksum"],
  ["Model backends and cache", "Stand-in and MLX adapters, one thread per model, which cached subject is dropped"],
  ["Model version check", "A line set on a different model version is withdrawn"],
  ["Compression tests", "The estimators and pass or fail rules; a requested rerun computes results again"],
  ["Monitor and evaluation", "Outside connections are flagged; percentiles, answer reading, intervals"],
], { x: L, y: 1.65, w: W, colW: [3.0, 8.83], rowH: 0.505, fontSize: 15, boldFirst: true });
text(s, `${TESTS} tests, all passing, with no model, graphics processor or network needed. They check that the software behaves correctly, not how often the models are right.`, L, 6.5, W, 0.45, { fontSize: 14, color: ACCENT });

// ================================================================ testing
s = content("Tests caught every planted fault, but one bug needed real models", "Testing");
label(s, "What is tested", L, 1.75, 5.5);
paras(s, ["Every rule, confidence signal and parser", "Statistical validity on repeated random draws: the certified rule stays within its limit and the plug-in rule does not", "The whole path: logs, calibration, running service, evaluation", "Several users at once, and live runs on real models", "Fault injection: 22 deliberate bugs, all 22 detected"], L, 2.2, 5.5, 4.3, { fontSize: 17, gap: 20 });
label(s, "The bug the stand-in model could not show", 7.0, 1.75, 5.55, { color: ACCENT });
text(s, "On the first live run, every request failed.", 7.0, 2.2, 5.55, 0.95, { fontFace: HEAD, fontSize: 23 });
text(s, "MLX ties the graphics processor to the thread that created a model, and the web server answers on other threads. All tests with the stand-in model had passed.\n\nWe gave each model its own thread. A new test fails if the bug returns.", 7.0, 3.3, 5.55, 2.8, { fontSize: 16, color: MUTED });

const st = readJSON("stress.json");
s = content("Under bad input and several users, no request failed", "Testing");
label(s, "Several users at once, real models", L, 1.75, 7.2);
table(s, ["Users", "Answers per minute", "Typical time", "Errors"], st.concurrency.map((c) => [String(c.clients), String(Math.round(c.throughput_per_min)), `${(c.p50_ms / 1000).toFixed(2)} s`, String(c.errors)]),
  { x: L, y: 2.2, w: 7.2, colW: [1.4, 2.4, 2.0, 1.4], rowH: 0.52, fontSize: 16 });
text(s, "These are measurements on a fanless laptop, not a controlled speed benchmark.", L, 5.4, 7.2, 0.4, { fontSize: 13, color: MUTED });
figure(s, 8.7, 1.6, 3.9, `${st.robustness_passed} of ${st.robustness_total}`, "hostile or malformed inputs handled, including a prompt-injection attempt", INK, 40);
figure(s, 8.7, 3.4, 3.9, "12 min", "long run with no slowdown or thermal warning", INK, 40);
figure(s, 8.7, 5.2, 3.9, "22 checks", "run by a script against the live service before each demonstration", INK, 40);

// ================================================================ results
pres.addSection({ title: "Results" });
// ================================================================ results
s = content("The certified rule stayed within the 10% allowance and kept half the questions", "Results");
label(s, "Keeping fewer answers means fewer mistakes", L, 1.65, 5.8);
label(s, `How often each rule broke its limit (${macros.realDraws} trials)`, 6.85, 1.65, 5.8);
s.addImage(fit(path.join(ROOT, "slides", "figures", "riskcov.png"), L, 2.1, 5.75, 4.05));
s.addImage(fit(path.join(ROOT, "slides", "figures", "violations.png"), 6.85, 2.1, 5.75, 4.05));
text(s, `Certified rule: broke it in ${macros.realViolLtt} of trials and kept ${macros.realKeptLtt}. The fixed 0.9 cut-off never broke it, but kept only ${macros.realKeptFixed} and promises nothing in advance. The two other rules broke it far too often.`, L, 6.3, W, 0.55, { fontSize: 15, color: ACCENT });
s.addNotes("Limit is a 25% error among kept answers; each rule may exceed it in at most 10% of trials. Same pool for calibration and test, new split every trial.");

s = content("Compression or a new subject can break a reused line", "Results");
text(s, "Share of trials that missed the error limit. The allowance is 10%.", L, 1.65, W, 0.35, { fontSize: 15, color: MUTED });
table(s, ["What changed", "Error limit", "Old line reused", "Line set to match", "Average error of kept answers when reused"], [
  ["Compression: 16-bit to 4-bit", "30%", { text: "59%", options: { bold: true, color: ACCENT } }, "8%", "30.3% (just over)"],
  ["Compression: 16-bit to 4-bit", "25%", { text: "51%", options: { bold: true, color: ACCENT } }, "–", "24.8% (under)"],
  ["New subjects (to science and engineering)", "30%", { text: "65%", options: { bold: true, color: ACCENT } }, "7%", "31.5% (over)"],
  ["New subjects (to science and engineering)", "25%", { text: "37%", options: { bold: true, color: ACCENT } }, "–", "24.1% (under)"],
], { x: L, y: 2.15, w: W, colW: [4.0, 1.35, 1.65, 1.8, 3.03], rowH: 0.62, fontSize: 15, boldFirst: true });
text(s, "These count how often the limit was crossed, not by how much. After a change of subject, setting the line again becomes useful from about 150 to 200 new labels; mixing them with old labels does not restore it.", L, 5.6, W, 0.65, { fontSize: 16 });
text(s, "The label results agree with Salem et al. (2026), so they confirm earlier work. The compression result here is one model pair on one question set.", L, 6.4, W, 0.5, { fontSize: 14, color: MUTED });

// ================================================================ compression checks
const qa = readJSON("quant_audit.json").cells;
const caseName = (c) => `${c.model.replace("Llama 3.2 ", "").replace("Llama 3.1 ", "").replace(" (from 8-bit)", " 8→4-bit").replace("Qwen 3.5 2B", "Qwen 2B")}, ${c.dataset}${c.role === "discovery" ? " †" : ""}`;
const pp = (x) => `${x >= 0 ? "+" : "−"}${Math.abs(100 * x).toFixed(1)}`;
const wrong = (c, k) => { const [lo, hi] = c.estimators[k].minus_truth_ci; return lo > 0 || hi < 0; };
const est = (c, k) => ({ text: pp(c.estimators[k].predicted_change) + (wrong(c, k) ? " *" : ""), options: wrong(c, k) ? { bold: true, color: ACCENT, fill: { color: TINT } } : {} });
s = content("Accuracy estimates made without labels were often wrong, but the evidence is weak", "Results");
table(s, ["Compressed model, question set", "Real change (points)", "DoC says", "ATC says", "ATC-entropy says", "Old cut-off broke"],
  qa.map((c) => [caseName(c), pp(c.true_change), est(c, "doc_msp"), est(c, "atc_msp"), est(c, "atc_ent"), `${c.reuse.filter((r) => r.breaks).length} of ${c.reuse.length} limits`]),
  { x: L, y: 1.65, w: W, colW: [3.25, 1.8, 1.5, 1.5, 1.85, 1.93], rowH: 0.43, fontSize: 14, boldFirst: true });
text(s, "* wrong by more than chance (95% paired bootstrap).  † seen before the rules were written.  DoC and ATC are published estimators that need no labels on the new model.", L, 5.3, W, 0.3, { fontSize: 12, color: MUTED });
text(s, "In the four new cases, 9 of 12 estimates were significantly wrong. But 6 of those come from the mixed 3/6-bit model; without it, 3 of 6. We call this an early observation.", L, 5.8, 7.0, 0.9, { fontSize: 16, color: ACCENT });
text(s, "Reusing the old cut-off broke in some cases only. Setting it again on the compressed model stayed within the allowance in all 7. The app withdraws a cut-off set on a different model version.", 8.1, 5.8, 4.48, 1.0, { fontSize: 13, color: MUTED });
s.addNotes("Our first idea, that the estimators miss the drop, did NOT replicate: 0 of 4 new testable cases. The broader claim, wrong in either direction, was formed after the first Qwen result and its rule was written before the ARC and mixed-bit cases existed. It met that rule, but without the mixed 3/6-bit build it is 3 of 6, all optimistic. Secondary estimators, significantly wrong in the 4 new cases: temperature-scaled DoC 4, temperature-scaled ATC 2, average confidence 3. Mean error in points: DoC 3.7, predicting no change 5.6, ATC 7.9, ATC-entropy 9.3. Three results below the break rule still missed more than 10% (11 to 14%). The 12 results share models and benchmarks, so they are not independent. AWQ and the 8-bit 8B on ARC did not fit in memory. Mixed 3/6-bit is a bit-allocation recipe, not a different quantization algorithm. One toolchain (MLX), multiple choice only.");


// ================================================================ head to head with the base papers
s = content("Set up on the model in use, the published certified rule broke its limit least", "Results");
label(s, "Calibrations that broke a 25% error limit", L, 1.65, 6.3);
s.addImage(fit(path.join(ROOT, "slides", "figures", "head_to_head.png"), L, 2.1, 6.3, 4.0));
const cas = cmp.cascade.filter((r) => r.alpha === null || Math.abs(r.alpha - 0.25) < 1e-9);
const casName = { "Always 8B (4-bit)": "Always 8B", "Always 3B (4-bit)": "Always 3B", "UCCI-style isotonic, calibrated at BF16": "UCCI-style",
  "Conformal-Cascade-style, calibrated at BF16": "Conformal-style", "Learn-then-Test, recalibrated at 4-bit": "LTT, recalibrated" };
label(s, "Whole cascade with the 8B model", 7.35, 1.65, 5.2);
table(s, ["Method", "Accuracy", "3B wrong", "Compute"], cas.map((r) => [casName[r.method], `${pct1(r.accuracy)}%`, r.kept_error === null ? "–" : `${(100 * r.kept_error).toFixed(0)}%`, `${(100 * r.compute).toFixed(0)}%`]),
  { x: 7.35, y: 2.1, w: 5.23, colW: [2.05, 1.13, 1.1, 0.95], rowH: 0.45, fontSize: 13, highlight: cas.findIndex((r) => r.method.startsWith("Learn-then-Test")) });
const ours = cas.find((r) => r.method.startsWith("Learn-then-Test"));
text(s, `It is within ${(pct1(cas[0].accuracy) - pct1(ours.accuracy)).toFixed(1)} points of the 8B model’s accuracy using ${(100 * (1 - ours.compute)).toFixed(0)}% less compute. The base methods save more compute, but are less accurate and their kept answers miss the 25% limit.`, 7.35, 5.05, 5.23, 1.1, { fontSize: 14 });
text(s, "Learn-then-Test is a published rule, not ours. Base methods are our re-implementations, not the authors’ code. Even when recalibrated, they broke the limit in 56–96% of calibrations. Table: 20 random splits, 400 test questions each.", L, 6.3, W, 0.55, { fontSize: 12, color: MUTED });
s.addNotes("This compares the base papers with a published certified rule. In the chart the base methods are as published: calibrated once, at full precision and on the original subjects. Deployed that way on a quantized model or new subjects, their kept answers break the promised error in 92-100% of calibrations. Learn-then-Test (Angelopoulos et al., 2021), not ours, recalibrated on the deployed model and on in-domain labels, breaks it in 4-7%, inside the 10% allowed. The advantage comes mostly from it being a certified bound: even recalibrated, the base rules break it in 56-96%. Honest trade-off: it keeps fewer answers on the small model.");

// ================================================================ the error target
s = content("A 15% limit more than halves kept errors, but ends the compute saving", "Results");
table(s, ["Error limit α", "Accuracy", "Kept answers wrong", "Kept by 3B", "Compute vs 8B"],
  tg.map((r) => [`${r.alpha.toFixed(2)}${Math.abs(r.alpha - 0.15) < 1e-9 ? "  (in use)" : ""}`, `${pct1(r.accuracy)}%`, `${pct1(r.kept_error)}%`, `${(100 * r.kept).toFixed(0)}%`, `${r.compute.toFixed(2)}×`]),
  { x: L, y: 1.65, w: 7.5, colW: [2.1, 1.25, 1.85, 1.1, 1.2], rowH: 0.52, fontSize: 15, highlight: tg.findIndex((r) => Math.abs(r.alpha - 0.15) < 1e-9) });
text(s, `Always 8B: ${pct1(t25.always_large_accuracy)}% at 1.00×`, L, 4.95, 7.5, 0.35, { fontSize: 13, color: MUTED });
text(s, "At 0.15 the cascade costs about what the 8B alone costs. Its value there is a fast path with a certified error limit, not a saving. The 3B model always runs first. 20 random splits, 400 test questions each.", L, 5.5, 7.5, 1.2, { fontSize: 14 });
text(s, "Going from 0.25 to 0.15", 8.75, 1.65, 3.8, 0.3, { fontSize: 13, color: MUTED });
figure(s, 8.75, 1.85, 3.8, `+${Math.round(100 * (t15.compute / t25.compute - 1))}%`, "more compute", INK, 38);
figure(s, 8.75, 3.45, 3.8, `−${Math.round(100 * (1 - t15.kept_error / t25.kept_error))}%`, `kept-answer error (${pct1(t25.kept_error)}% to ${pct1(t15.kept_error)}%)`, ACCENT, 38);
figure(s, 8.75, 5.05, 3.8, `+${(100 * (t15.accuracy - t25.accuracy)).toFixed(1)} pts`, `accuracy (${pct1(t15.accuracy)}%; 8B alone ${pct1(t15.always_large_accuracy)}%)`, INK, 38);
s.addNotes("The limit is a setting. Going from 0.25 to 0.15 raised compute by about a quarter, more than halved the error of the kept answers, and lifted accuracy slightly, to about the same as or just above always using the 8B model. Do not claim a compute saving at 0.15.");

// ================================================================ production tests
function wilson(k, n) {
  const z = 1.96, p = k / n, d = 1 + z * z / n, c = (p + z * z / (2 * n)) / d, h = z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d;
  return [Math.max(0, c - h), Math.min(1, c + h)];
}
function summary(stem) {
  const rows = readJSONL(`${stem}.questions.jsonl`).filter((r) => !r.error);
  const kept = rows.filter((r) => !r.escalated);
  const right = rows.filter((r) => r.answer === r.gold).length, kw = kept.filter((r) => r.answer !== r.gold).length;
  const small = rows.filter((r) => r.small_answer === r.gold).length;
  return { n: rows.length, acc: right / rows.length, accCI: wilson(right, rows.length), small: small / rows.length, err: kw / kept.length, errCI: wilson(kw, kept.length), errors: readJSONL(`${stem}.questions.jsonl`).length - rows.length };
}
const arc = summary("live_arc_alpha015"), m500 = summary("live_mmlu500_alpha015");
s = content("None of the 1,665 live evaluation requests failed", "Results");
const ci = (v, c) => `${pct1(v)}% (${pct1(c[0])}–${pct1(c[1])})`;
table(s, ["Question set", "n", "Accuracy (95% interval)", "3B alone", "Kept wrong (limit 15%)", "Failed"], [
  ["ARC-Challenge, not used to calibrate", arc.n.toLocaleString(), ci(arc.acc, arc.accCI), `${pct1(arc.small)}%`, ci(arc.err, arc.errCI), String(arc.errors)],
  ["MMLU, held out", String(m500.n), ci(m500.acc, m500.accCI), `${pct1(m500.small)}%`, ci(m500.err, m500.errCI), String(m500.errors)]],
  { x: L, y: 1.7, w: W, colW: [3.35, 0.75, 2.55, 1.15, 3.08, 0.95], rowH: 0.56, fontSize: 14, boldFirst: true });
text(s, "ARC is grade-school science from a different source, and the rule was not changed for it. The 8B answered only passed-on questions there, so its accuracy alone is unknown. One good result does not show the limit carries over to any new kind of question.", L, 3.55, W, 0.65, { fontSize: 13, color: MUTED });
figure(s, L, 4.4, 3.5, `${pct1(arc.err)}%`, "of kept answers wrong on ARC, inside the 15% limit");
figure(s, 4.9, 4.4, 3.7, `${pct1(m500.err)}%`, "of kept answers wrong on 500 held-out MMLU questions, just over the limit", ACCENT);
text(s, "The limit is a promise about how often setting the line succeeds, not about each run. This one sample has a wide range that includes 15%. Averaged over 20 splits, the figure is 9.5%.", 9.05, 4.75, 3.53, 1.9, { fontSize: 14 });
s.addNotes("The rule was calibrated on MMLU only and its kept-answer error on ARC was within 15%. On 500 MMLU questions the error, 15.5%, is just above the 15% limit; the 95% interval includes the limit, and one sample cannot test a promise made over calibrations; the split-averaged value is 9.5%. Free memory dipped to 10% once during the long run: close other apps.");

// ================================================================ conclusion
pres.addSection({ title: "Conclusion" });
s = content("All five objectives were delivered, with stated limits", "Conclusion");
table(s, ["", "Evidence", "Limit to state"], [
  ["O1  Local cascade", "3B and 8B 4-bit behind one web service", "Four-option questions only"],
  ["O2  Certified line", `Broke a 25% limit in ${macros.realViolLtt} of ${macros.realDraws} trials; 10% allowed`, "Needs like-for-like questions and the same model"],
  ["O3  Compression and subjects", "Both measured; about 150 to 200 new labels after a subject change", "Few models and benchmarks"],
  ["O4  Nothing leaves", "No outside connection seen in the recorded checks", "Short connections could be missed; capture planned"],
  ["O5  Tools and comparison", `Workbench, evaluation tool, ${TESTS} tests, comparison with published methods`, "Comparisons are our re-implementations"],
], { x: L, y: 1.65, w: W, colW: [3.0, 5.15, 3.68], rowH: 0.8, fontSize: 15, boldFirst: true });

s = content("We propose no new algorithm; what we add is a system and measurements", "Conclusion");
label(s, "Not new: published work", L, 1.8, 5.4);
paras(s, ["Small model first, large model when unsure", "The certified threshold (Learn-then-Test, 2021)", "Certified thresholds inside a cascade", "Recalibrating on the compressed model", "How many labels a new domain needs"], L, 2.3, 5.3, 4.2, { fontSize: 17, gap: 20, color: MUTED });
label(s, "What we add", 6.95, 1.8, 5.6, { color: ACCENT });
paras(s, ["A working system on one laptop, with a check for outside connections", "A test of shortcuts for approving a compressed model: 3 models from 2 families, 2 benchmarks, 7 cases", "Label-free estimates sometimes missed badly, though on average DoC beat assuming no change", "Reusing an old line broke the limit in some cases only", "Failed ideas and cases that did not run are reported"], 6.95, 2.3, 5.6, 4.4, { fontSize: 17, gap: 20 });
s.addNotes("Say it plainly: no new algorithm. It is an empirical study. We found no earlier test of these two estimators on compressed models in our searches, which were not exhaustive. The practical use: before shipping a compressed model, score that exact version on labelled questions.");

s = content("Limitations", "Conclusion");
table(s, ["Limit", "What it means"], [
  ["Scope of compression tests", "Two Llama sizes and one Qwen model, two multiple-choice benchmarks, one toolchain (MLX)"],
  ["Cases are related", "Several share a model or benchmark, so they are not independent"],
  ["Not covered", "GPTQ, AWQ and free-text answers"],
  ["Memory", "The more accurate 8-bit 8B model does not fit beside the 3B model on this laptop"],
  ["Cost at the 15% limit", `The cascade costs about as much as the 8B alone (${t15.compute.toFixed(2)}×)`],
  ["Still to be done", "Refinery question set, packet capture, controlled speed benchmark"],
], { x: L, y: 1.75, w: W, colW: [3.4, 8.43], rowH: 0.68, fontSize: 16, boldFirst: true });

s = content("Future scope", "Conclusion");
label(s, "Next steps", L, 1.75, 7.2);
paras(s, ["Repeat the compression tests with GPTQ and AWQ, on a larger machine and on free-text tasks", "A refinery question set of at least 500 questions, each checked by a second person", "Document retrieval, document and image input, and agents with many tools", "A 24 GB machine or an NVIDIA card: the 8-bit large model and a controlled speed study", "A packet capture to confirm the monitor from outside the service"], L, 2.2, 7.2, 4.6, { fontSize: 18, gap: 22 });
label(s, "Research paper", 8.6, 1.75, 3.98, { color: ACCENT });
text(s, "A draft in IEEE format is written. It is not yet submitted, and three results are still pending.\n\nTarget: EACL 2027 Student Research Workshop; fallback NAACL 2027.", 8.6, 2.2, 3.98, 3.0, { fontSize: 16 });

s = content("Tools used", "Conclusion");
table(s, ["For", "Tools"], [["Language and tests", "Python 3.12, uv, pytest, ruff"], ["Models", "Llama 3.2 3B and Llama 3.1 8B (4-bit), run with Apple MLX (mlx-lm)"], ["Service", "FastAPI and Uvicorn, with a LangGraph workflow"], ["Design", "UML diagrams in PlantUML; weighted decision matrices"], ["Packaging", "Docker through OrbStack"], ["Notebooks", "Jupyter in VS Code"], ["Report and paper", "LaTeX, compiled with Tectonic"], ["Hardware", "MacBook Air, Apple M5, 16 GB, no fan"]],
  { x: L, y: 1.65, w: W, colW: [3.0, 8.83], rowH: 0.54, fontSize: 16, boldFirst: true });

const REFS = ["Angelopoulos et al. Learn then Test: calibrating predictive algorithms to achieve risk control. 2021.", "Hendrycks et al. Measuring massive multitask language understanding (MMLU). ICLR, 2021.", "Clark et al. Think you have solved question answering? Try ARC, the AI2 reasoning challenge. 2018.", "Kotte. UCCI: calibrated uncertainty for cost-optimal LLM cascade routing. 2026.", "Dou, Lian, Li. Conformal Cascade: distribution-free accuracy guarantees for multi-tier LLM inference. 2026.", "Hao et al. RACER: risk-aware calibrated efficient routing for large language models. 2026.", "Guo, Wu, Yiu. RouteNLP: closed-loop LLM routing with conformal cascading and distillation co-optimization. 2026.", "Jung, Brahman, Choi. Trust or Escalate: LLM judges with provable guarantees for human agreement. 2025.", "Pona et al. Calibrate-Then-Delegate: safety monitoring with risk and budget guarantees via model cascades. 2026.", "Zellinger, Thomson. Efficiently deploying LLMs with controlled risk. 2024.", "Dekoninck, Baader, Vechev. A unified approach to routing and cascading for LLMs. 2024.", "Hu et al. RouterBench: a benchmark for multi-LLM routing system. 2024.", "Proskurina et al. When quantization affects confidence of large language models? NAACL Findings, 2024.", "Cacioli. Quantisation reshapes the metacognitive geometry of language models. 2026.", "Salem et al. Hierarchical group-conditional conformal risk control for selective prediction in language models. 2026.", "Lin et al. Domain-shift-aware conformal prediction for large language models. 2025.", "Kotte. When can conformal risk control certify LLM outputs? 2026.", "Gamma et al. Design Patterns: Elements of Reusable Object-Oriented Software. 1994.", "Fowler. Patterns of Enterprise Application Architecture. 2002.", "Apple machine learning research. MLX: an array framework for Apple silicon.", "Ramírez. FastAPI.", "LangChain. LangGraph.", "Guo et al. On calibration of modern neural networks. ICML, 2017.", "Guillory et al. Predicting with confidence on unseen distributions. ICCV, 2021.", "Garg et al. Leveraging unlabeled data to predict out-of-distribution performance. ICLR, 2022."];
[[0, 12, "References (1 of 2)"], [12, REFS.length, "References (2 of 2)"]].forEach(([a, b, title]) => {
  const r = content(title, "Conclusion");
  paras(r, REFS.slice(a, b).map((t, i) => `[${a + i + 1}]  ${t}`), L, 1.55, W, 5.3, { fontSize: 14, gap: 11 });
});

// ================================================================ questions
s = pres.addSlide({ masterName: "CLOSING", sectionTitle: "Conclusion" });
s.addText("Thank you. Questions?", { placeholder: "title" });
[["A working local system", "Two open-weight models on one laptop."], ["A limit you can test", "A published rule sets when the small model’s answer is kept."], ["Check before shipping", "In our tests, setting the rule again on the compressed model was the check that stayed within its allowance."]].forEach(([h, b], i) => {
  const x = L + i * 4.05;
  text(s, h, x, 3.2, 3.6, 0.8, { fontFace: HEAD, fontSize: 21, color: PAPER });
  text(s, b, x, 4.15, 3.6, 1.3, { fontSize: 15, color: "C4C8CE" });
});
text(s, "Report, diagrams, code and logs are in the project repository.", L, 6.5, W, 0.4, { fontSize: 13, color: "C4C8CE" });

// ================================================================ backup
pres.addSection({ title: "Backup" });
// ================================================================ live, same 100 questions
s = content("Backup: the same 100 unseen questions under both settings", "Backup");
const liveRow = (k, f) => [k, f(l25), { text: f(l15), options: { bold: true, fill: { color: TINT } } }];
table(s, ["", "α = 0.25", "α = 0.15 (in use)"], [
  liveRow("Accuracy", (r) => `${pct1(r.accuracy)}%`), liveRow("Kept answers wrong", (r) => `${pct1(1 - r.accepted_accuracy)}%`),
  liveRow("Sent to the 8B", (r) => `${(100 * r.escalation_rate).toFixed(0)}%`), liveRow("Outside connections", (r) => `none in ${r.egress.polls} checks`)],
  { x: L, y: 1.75, w: 8.1, colW: [2.9, 2.6, 2.6], rowH: 0.66, fontSize: 18, boldFirst: true });
text(s, "100 questions is one sample of a long-run promise. A single run can land either side of the limit, so quote the 20-split study for the claim.", 9.25, 1.9, 3.33, 2.6, { fontSize: 16, color: ACCENT });
text(s, "The live service’s probabilities were replayed against the saved logs and were identical, also with several subjects cached at once.", L, 5.5, W, 0.6, { fontSize: 15, color: MUTED });

diagram("Backup: service layer classes", "Backup", "05_class_service.png", [["Facade", "One function builds the web service."], ["Contracts", "Every request and reply has a declared shape."]]);

(async () => {
  await pres.writeFile({ fileName: OUT });
  if (THEME_JS) {
    const { applyTheme } = require(THEME_JS);
    await applyTheme(OUT, THEME);
  }
  console.log("wrote", path.relative(ROOT, OUT));
})();
