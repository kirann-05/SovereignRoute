// Build the end-semester final review deck: 13 overview slides (the speaker explains; detail sits in the notes), in the order of the final report.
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
  text(s, caption, x, y + 0.98, w, 0.85, { fontSize: 17, color: MUTED });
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

const SHOT = (n) => path.join(ROOT, "slides", "figures", n);
const gv = (k) => `${Math.round(100 * Number(macros[k]))}%`;
const bold = (t) => ({ text: t, options: { bold: true, color: ACCENT } });

// ================================================================ 1 title (the department's standard first page)
pres.addSection({ title: "Opening" });
let s = pres.addSlide({ sectionTitle: "Opening" });
s.background = { color: PAPER };
s.addImage(fit(SHOT("kle_tech_logo.png"), 4.3, 0.3, 4.73, 1.1));
text(s, "7th Semester Senior Design Project: End-Semester Final Review", 0.6, 1.55, 12.13, 0.4, { fontSize: 16, color: MUTED, align: "center" });
text(s, "SovereignRoute: Calibrated Model Escalation for Sovereign On-Premise Serving of Open-Weight Language Models", 1.3, 2.05, 10.73, 1.55, { fontFace: HEAD, fontSize: 34, align: "center", valign: "middle" });
s.addText([{ text: "Project Guide: ", options: { color: MUTED } }, { text: "Nirmala Patil", options: { bold: true, color: INK } }, { text: "          Team ", options: { color: MUTED } }, { text: "93", options: { bold: true, color: INK } }],
  { x: 0.6, y: 3.8, w: 12.13, h: 0.5, fontFace: SANS, fontSize: 19, align: "center", margin: 0, isTextBox: true });
const team = [["Laxmi Bankadamani", "01FE23BCS146"], ["Udita Banchhode", "01FE23BCS095"], ["Kiran Patil", "01FE24BCI407"], ["Pramod", "01FE21BCS056"]];
table(s, ["Name", "USN"], team, { x: 3.17, y: 4.6, w: 7.0, colW: [4.4, 2.6], rowH: 0.44, fontSize: 17 });

// A short line with a bold lead, used for every overview list.
function points(s, items, x, y, w, step, o) {
  const opt = o || {};
  items.forEach(([h, b], i) => {
    text(s, h, x, y + i * step, w, 0.4, { fontSize: opt.head || 20, bold: true });
    if (b) text(s, b, x, y + i * step + 0.42, w, step - 0.46, { fontSize: opt.body || 19, color: MUTED });
  });
}
const takeaway = (s, t) => text(s, t, L, 6.35, W, 0.55, { fontSize: 20, color: ACCENT });

// ================================================================ 2 problem and solution
pres.addSection({ title: "Problem" });
s = content("Problem and solution", "Problem");
points(s, [["Problem", "Some data cannot leave the organisation. A small local model is quick but errs more; a large one is better but costlier. A cut-off guessed by hand promises nothing."], ["Our solution", "The small model answers first. The large model is asked only when the small one is not sure enough."]], L, 1.55, W, 1.25);
node(s, 0.75, 4.55, 2.1, 0.95, "Question");
arrow(s, 2.85, 5.02, 3.5, 5.02);
node(s, 3.5, 4.55, 2.3, 0.95, "Small model", "Llama 3B");
arrow(s, 5.8, 5.02, 6.5, 5.02);
node(s, 6.5, 4.55, 2.55, 0.95, "Sure enough?", "line set by a published rule", true);
arrow(s, 9.05, 4.8, 10.2, 4.35);
arrow(s, 9.05, 5.25, 10.2, 5.7);
text(s, "yes", 9.4, 4.2, 0.6, 0.25, { fontSize: 13, color: MUTED });
text(s, "no", 9.4, 5.65, 0.6, 0.25, { fontSize: 13, color: MUTED });
node(s, 10.2, 3.95, 2.38, 0.8, "Keep the answer");
node(s, 10.2, 5.3, 2.38, 0.8, "Ask Llama 8B");
takeaway(s, "Everything runs on one 16 GB laptop.");
s.addNotes("Why a guessed cut-off is not enough: on 3,000 MMLU questions the 3B model was 70.2% sure on average but right 58.1% of the time. The rule is Learn-then-Test (published 2021, not ours). Its limit is on the long-run error of the answers the small model keeps, under conditions: candidate lines fixed without the calibration questions, calibration and later questions drawn at random from one source with the same model and prompt; the at-least-90% probability is over the draw of calibration questions. It says nothing about one answer, and the 8B model can be wrong too.");

// ================================================================ 3 literature and gap
s = content("What is known, and what we asked", "Problem");
table(s, ["Already published", "Examples"], [
  ["Cascades: small model first", "UCCI, Conformal Cascade"],
  ["Certified cut-offs", "Learn-then-Test, Jung et al."],
  ["Compression changes model confidence", "Proskurina et al."],
  ["Checking calibration after a model changes", "Salem et al., Doula and Mühlhäuser"],
], { x: L, y: 1.65, w: W, colW: [6.4, 5.43], rowH: 0.72, fontSize: 20, boldFirst: true });
text(s, "Our question: after we compress the model or change the subject, can we still trust the cut-off?", L, 5.35, W, 0.5, { fontSize: 22 });
takeaway(s, "We claim no new method and no new general finding.");
s.addNotes("Neither UCCI nor Conformal Cascade promises a limit on the error of kept answers. Recalibrating on the compressed model and the need for labels from a new subject are already published. Doula and Mühlhäuser studied calibration reuse across precision for prediction-set coverage. Dominguez et al. tested teacher-calibrated ATC and DoC on quantized image classifiers. Our search was limited: not finding our exact setting does not show nobody studied it.");

// ================================================================ 4 objectives
s = content("Objectives", "Problem");
table(s, ["", "What we set out to do"], [
  ["O1", "Run a small and a large open-weight model on one machine"],
  ["O2", "Decide when to ask the large one, using a certified rule"],
  ["O3", "Test what compression or a new subject does to that rule"],
  ["O4", "Check that the service makes no outside connections"],
  ["O5", "Deliver a web page, an evaluation tool and tests"],
], { x: L, y: 1.65, w: W, colW: [1.0, 10.83], rowH: 0.74, fontSize: 21, boldFirst: true });
takeaway(s, "12 functional and 10 non-functional requirements, mapped in the report.");
s.addNotes("O4 is met only in the sense of repeated checks (polling), not a packet capture. O5 also includes a comparison with simpler rules modelled on parts of published methods. The speed target (under 1 s when cached) was only partly shown. Constraints: one fanless MacBook Air M5 with 16 GB; four-option multiple-choice questions; one user at a time. Retrieval, image input and many-tool agents are outside the scope.");

// ================================================================ 5 architecture
pres.addSection({ title: "Design and build" });
s = content("System architecture", "Design and build");
s.addImage(fit(FIG("02_architecture.png"), 0.5, 1.4, 7.0, 5.5));
points(s, [["Live service", "Web interface, the cascade and two models"], ["Offline study", "Collects answers, tests and sets the cut-off"], ["Checks", "Connection monitor and evaluation tool"]], 8.0, 1.95, 4.58, 1.45);
s.addNotes("Ten modules: M1 API, M2 cascade router, M3 policy and calibration, M4 model backends, M5 LangGraph workflow, M6 study pipeline, M7 connection monitor, M8 evaluation harness, M9 Docker packaging (stand-in models), M10 difficulty predictor (built, did not help, not used). /answer runs the plain cascade; /agent/run runs the same decision through LangGraph with a step trace. The subject label in that workflow does not change the routing.");

// ================================================================ 6 design choices
s = content("Key design choices", "Design and build");
table(s, ["Need", "Choice", "Main reason"], [
  ["Run models locally", "MLX", "Suits the laptop’s GPU"],
  ["Set the cut-off", "Learn-then-Test", "Proven limit under stated conditions"],
  ["Serve requests", "FastAPI", "Checks input, documents itself"],
  ["Trace the decision", "LangGraph", "Records each step"],
  ["Watch connections", "lsof polling", "Needs no administrator rights"],
], { x: L, y: 1.65, w: W, colW: [3.5, 3.0, 5.33], rowH: 0.74, fontSize: 20, boldFirst: true });
takeaway(s, "Built to fail safe: if no cut-off can be certified, every question goes to the large model.");
s.addNotes("Each choice was scored against alternatives; the scores are the team's judgement and the alternatives were not benchmarked. Patterns used: Strategy, Adapter, Factory, Facade, Repository, dependency injection, state machine, plus one thread per model (added after the first live run failed on every request, because MLX ties the GPU to the thread that created the model). Ten design principles are listed in the report.");

// ================================================================ 7 implementation
s = content("What we built", "Design and build");
s.addImage(fit(SHOT("ui_ask.png"), 0.5, 1.4, 8.0, 4.85));
text(s, "Earlier version of the page; its status lines overstate what the connection checks show.", 0.55, 6.4, 7.9, 0.35, { fontSize: 12, color: MUTED });
points(s, [["Kiran Patil", "Routing, calibration, study, deployment"], ["Udita Banchhode", "Orchestration interface, Docker"], ["Laxmi Bankadamani", "Evaluation, connection monitor"], ["Pramod", "Slides and documentation"]], 8.9, 1.6, 3.68, 1.2, { head: 18, body: 15 });
s.addNotes("The screen shows a physics question: the 3B model was 47% sure, below the 86% line, so the 8B model was asked. Both chose the wrong option. Passing a question on does not guarantee a right answer.");

// ================================================================ 8 testing
pres.addSection({ title: "Testing" });
const arc = readJSON("live_arc_alpha015.json"), mm = readJSON("live_mmlu500_alpha015.json");
const polls = [l25, l15, arc, mm].reduce((a, r) => a + r.egress.polls, 0);
s = content("Testing", "Testing");
figure(s, L, 2.0, 3.7, `${TESTS}`, "automated tests, all passing", INK, 60);
figure(s, 4.8, 2.0, 3.7, (arc.n_requests + mm.n_requests).toLocaleString("en-US"), "requests in two live runs with real models, none failed", INK, 60);
figure(s, 8.85, 2.0, 3.7, "0", `outside connections seen in ${polls.toLocaleString("en-US")} checks over four live runs`, INK, 60);
takeaway(s, "The connection check can miss short connections: it is evidence, not proof.");
s.addNotes("Automated tests use a stand-in model: they check the software, not model accuracy. They cover every rule and confidence score, the whole path from logs to evaluation, web errors and resumed runs. With 1 to 8 users at once there were no errors (95 to 254 answers a minute in one short run, not a speed benchmark). 22 unusual or bad requests got the expected status codes; that is not a security audit. The monitor also cannot see the operating system's DNS lookups.");

// ================================================================ 9 certified rule
pres.addSection({ title: "Results" });
s = content("Result 1: the certified rule stayed within its allowance", "Results");
s.addImage(fit(SHOT("violations.png"), L, 1.5, 7.3, 5.2));
figure(s, 8.6, 1.7, 3.98, macros.realViolLtt, "of trials broke the 25% error limit (10% allowed)", ACCENT, 60);
figure(s, 8.6, 3.9, 3.98, macros.realKeptLtt, "of answers kept by the small model", INK, 60);
text(s, "No change in model or subject.", 8.6, 6.0, 3.98, 0.4, { fontSize: 16, color: MUTED });
s.addNotes(`${macros.realDraws} repeated calibrations on real MMLU answers. The plug-in and isotonic rules broke the limit more often, but they aim only at an average and carry no 10% allowance, so this is expected. The fixed 0.9 cut-off never broke it but kept only ${macros.realKeptFixed} and promises nothing in advance. We draw a new split in every trial; we changed to this after seeing that earlier single-split numbers depended on the split.`);

// ================================================================ 10 reuse
s = content("Result 2: reusing an old cut-off can break the limit", "Results");
text(s, "Share of trials that broke a 30% error limit (10% allowed)", L, 1.7, W, 0.4, { fontSize: 18, color: MUTED });
table(s, ["What changed", "Old cut-off reused", "No change"], [
  ["Model compressed (16-bit to 4-bit)", bold("59%"), gv("gvrLTTQuantQuantAThirty")],
  ["New subjects (science and engineering)", bold("65%"), gv("gvrLTTNoneThirty")],
], { x: L, y: 2.3, w: W, colW: [6.4, 2.9, 2.53], rowH: 0.85, fontSize: 22, boldFirst: true });
text(s, "Compressed model", L, 5.0, 2.5, 0.4, { fontSize: 18, bold: true });
text(s, "New subject", L, 5.62, 2.5, 0.4, { fontSize: 18, bold: true });
text(s, "Setting the cut-off again on the compressed model stayed within the allowance.", 3.4, 5.0, 9.18, 0.4, { fontSize: 18, color: MUTED });
text(s, "With few labels from a new subject, the rule mostly kept nothing.", 3.4, 5.62, 9.18, 0.4, { fontSize: 18, color: MUTED });
takeaway(s, "Check the cut-off again before a changed model goes into service.");
s.addNotes("These count how often the limit was crossed, not by how much. At a 25% limit reuse broke it in 51% and 37% of trials, although the average kept error stayed under 25% (24.8% and 24.1%). The compression figure is one model pair on one question set; in our seven-case study reuse broke in some cases and not others. We also tested label-free accuracy estimates (DoC, ATC) as a shortcut: in the four new cases 9 of 12 were significantly wrong, but 6 come from one heavily compressed build (3 of 6 without it), they were used outside their design, and DoC on average still beat assuming no change. Treat it as an early observation. New-subject labels: kept nothing in 89% of trials with 50 labels and 7% with 300; no enough-labels cut-off was fixed in advance.");

// ================================================================ 11 final system
s = content("Result 3: the final system, with a 15% error limit", "Results");
figure(s, L, 1.7, 3.7, `${pct1(t15.accuracy)}%`, `accuracy, against ${pct1(t15.always_large_accuracy)}% for the large model alone`, INK, 56);
figure(s, 4.8, 1.7, 3.7, `${pct1(t15.kept_error)}%`, "of the small model’s kept answers were wrong", ACCENT, 56);
figure(s, 8.85, 1.7, 3.7, `${t15.compute.toFixed(2)}×`, "compute against the large model alone: no saving", INK, 56);
text(s, "Offline replay, average of 20 splits. In live runs, kept answers were wrong:", L, 3.8, W, 0.4, { fontSize: 18, color: MUTED });
table(s, ["Live question set", "Kept answers wrong", "Limit"], [
  ["ARC-Challenge (1,165 questions)", "9.5%", "15%"],
  ["MMLU (500 further questions)", bold("15.5%, just over"), "15%"],
], { x: L, y: 4.25, w: W, colW: [6.4, 3.6, 1.83], rowH: 0.5, fontSize: 18, boldFirst: true });
takeaway(s, "15% was chosen after seeing results, so the stated probability does not cover that choice.");
s.addNotes("The MMLU 95% range is 10.7 to 21.9%, which includes 15%; one run cannot confirm or disprove a long-run promise. Raising strictness from 25% to 15% cost about 23% more compute and cut kept-answer error by more than half. If asked about the base papers: neither UCCI nor Conformal Cascade was reproduced. We compared two simpler rules modelled on parts of them. At a 25% limit, calibrating on the deployed 4-bit model lowered kept error for all three rules; Learn-then-Test (published, not ours) was lowest but kept fewer answers and used more compute. This is not a result against either paper.");

// ================================================================ 12 conclusion
pres.addSection({ title: "Conclusion" });
s = content("Conclusion", "Conclusion");
points(s, [["What we delivered", "A working two-model cascade on one laptop, with a conditional error limit"], ["What we learned", "A cut-off should be checked again when the model or subject changes"], ["Limits", "Multiple-choice only, few models, connection check is not proof"], ["Next", "More compression methods, free-text tasks, packet capture"]], L, 1.5, W, 1.15);
text(s, "Thank you. Questions?", L, 6.2, W, 0.6, { fontFace: HEAD, fontSize: 28 });
s.addNotes("Not new: the cascade idea, Learn-then-Test, certified thresholds in a cascade, recalibrating after compression. We claim no new method and no new general finding. Objectives: O1, O2 and O5 delivered; O3 measured on a few models; O4 met only in the polling sense. Future work also includes a checked process-industry question set, a controlled speed study, retrieval, image input and many-tool agents.");

// ================================================================ 13 references
s = content("Key references", "Conclusion");
paras(s, [
  "Angelopoulos et al. Learn then Test: calibrating predictive algorithms to achieve risk control. 2021.",
  "Hendrycks et al. Measuring massive multitask language understanding. ICLR, 2021.",
  "Clark et al. Think you have solved question answering? Try ARC. 2018.",
  "Kotte. UCCI: calibrated uncertainty for cost-optimal LLM cascade routing. arXiv, 2026.",
  "Dou, Lian, Li. Conformal Cascade: accuracy guarantees for multi-tier LLM inference. arXiv, 2026.",
  "Jung, Brahman, Choi. Trust or Escalate: LLM judges with provable guarantees. ICLR, 2025.",
  "Proskurina et al. When quantization affects confidence of large language models? NAACL Findings, 2024.",
  "Salem et al. Group-conditional conformal risk control for selective prediction. arXiv, 2026.",
  "Doula, Mühlhäuser. Auditing conformal prediction under inference-time model shift. arXiv, 2026.",
], L, 1.65, W, 4.4, { fontSize: 17, gap: 16 });
text(s, "The full list of 27 references is in the project report.", L, 6.4, W, 0.4, { fontSize: 15, color: MUTED });

(async () => {
  await pres.writeFile({ fileName: OUT });
  if (THEME_JS) {
    const { applyTheme } = require(THEME_JS);
    await applyTheme(OUT, THEME);
  }
  console.log("wrote", path.relative(ROOT, OUT));
})();
