"use strict";

const DEFAULT_PROBLEM = {
  title: "Wide Integer Sum",
  statement: "Given n integers, print their sum. Values may be large enough that the sum exceeds a signed 32-bit integer.",
  topic: "math",
  constraints: {
    n: { min: 1, max: 200000 },
    a: { min: -1000000000, max: 1000000000, count: "n", kind: "int" }
  },
  input_format: ["{n}", "{a:space}"],
  misconception_overrides: {
    overflow_int_sum: { n: 3, a: [1000000000, 1000000000, 1000000000] }
  },
  time_limit_ms: 2000
};

const DEFAULT_REFERENCE = `#include <iostream>
using namespace std;
int main() {
    int n; if (!(cin >> n)) return 0;
    long long sum = 0;
    for (int i = 0; i < n; ++i) { long long x; cin >> x; sum += x; }
    cout << sum << '\\n';
}`;

const DEFAULT_CANDIDATE = `#include <iostream>
using namespace std;
int main() {
    int n; if (!(cin >> n)) return 0;
    int sum = 0; // common 32-bit overflow mistake
    for (int i = 0; i < n; ++i) { int x; cin >> x; sum += x; }
    cout << sum << '\\n';
}`;

const $ = (selector) => document.querySelector(selector);
const problemEditor = $("#problem-json");
const referenceEditor = $("#reference-code");
const candidateEditor = $("#candidate-code");
const activity = $("#activity");
const results = $("#results");
const reportLinkWrap = $("#report-link-wrap");

problemEditor.value = JSON.stringify(DEFAULT_PROBLEM, null, 2);
referenceEditor.value = DEFAULT_REFERENCE;
candidateEditor.value = DEFAULT_CANDIDATE;

function setActivity(message, state = "ready") {
  activity.textContent = message;
  activity.dataset.state = state;
}

function readProblem(includeSolutions = false) {
  let problem;
  try {
    problem = JSON.parse(problemEditor.value);
  } catch (error) {
    throw new Error(`Problem JSON: ${error.message}`);
  }
  if (!problem || typeof problem !== "object" || Array.isArray(problem)) {
    throw new Error("Problem JSON must be an object.");
  }
  if (includeSolutions) {
    const language = $("#language").value;
    if (!referenceEditor.value.trim() || !candidateEditor.value.trim()) {
      throw new Error("Paste both a reference solution and a candidate solution before validation.");
    }
    problem.intended = { language, code: referenceEditor.value };
    problem.candidates = [{ language, name: "candidate", code: candidateEditor.value }];
  }
  return problem;
}

async function post(path, payload) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || `Request failed (${response.status}).`);
  return body;
}

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function clearResults() {
  results.replaceChildren();
  reportLinkWrap.hidden = true;
}

function showAnalysis(analysis) {
  clearResults();
  const card = element("section", "result-card");
  card.append(element("p", "eyebrow", "PROBLEM ANALYSIS"));
  card.append(element("h3", "result-title", `Topic: ${analysis.topic}`));
  const assumptions = element("div", "result-section");
  assumptions.append(element("h4", "", "Assumptions to check"));
  const list = element("ul", "compact-list");
  (analysis.assumptions || []).forEach((item) => list.append(element("li", "", item)));
  assumptions.append(list);
  card.append(assumptions);
  const misconceptions = element("div", "result-section");
  misconceptions.append(element("h4", "", "Likely misconceptions"));
  const mcList = element("ul", "compact-list");
  (analysis.misconceptions || []).forEach((item) => {
    mcList.append(element("li", "", `${item.id}: ${item.title}`));
  });
  misconceptions.append(mcList);
  card.append(misconceptions);
  results.append(card);
}

function showTests(tests) {
  clearResults();
  results.append(element("p", "eyebrow", `${tests.length} SEEDED CASE${tests.length === 1 ? "" : "S"}`));
  tests.forEach((test) => {
    const details = element("details", "test-card");
    const summary = element("summary", "test-summary");
    summary.append(element("strong", "", `#${test.id} · ${test.misconception_id}`));
    summary.append(element("span", "kind-pill", test.kind));
    details.append(summary);
    details.append(element("p", "why-text", test.why));
    details.append(element("pre", "input-preview", test.input));
    const copy = element("button", "copy-button", "Copy input");
    copy.type = "button";
    copy.addEventListener("click", async () => {
      await navigator.clipboard.writeText(test.input);
      copy.textContent = "Copied";
      window.setTimeout(() => { copy.textContent = "Copy input"; }, 1200);
    });
    details.append(copy);
    results.append(details);
  });
}

function showReport(report) {
  clearResults();
  const summary = report.summary || {};
  const card = element("section", "result-card summary-card");
  card.append(element("p", "eyebrow", "EFFECTIVENESS SUMMARY"));
  card.append(element("h3", "result-title", report.title || "Validation report"));
  const metrics = element("div", "metric-grid");
  [
    ["Cases", summary.total], ["Mismatches", summary.failures],
    ["Matches", summary.matches], ["Effectiveness", summary.effectiveness_score]
  ].forEach(([label, value]) => {
    const metric = element("div", "metric");
    metric.append(element("span", "metric-value", String(value ?? 0)));
    metric.append(element("span", "metric-label", label));
    metrics.append(metric);
  });
  card.append(metrics);
  results.append(card);

  const failures = (report.tests || []).filter((test) => test.verdict === "MISMATCH" || test.verdict === "ERROR");
  if (!failures.length) results.append(element("p", "success-note", "No candidate mismatch found on generated tests."));
  failures.forEach((test) => {
    const details = element("details", "test-card failure-card");
    details.append(element("summary", "test-summary", `#${test.id} · ${test.verdict} · ${test.misconception_id}`));
    details.append(element("p", "why-text", test.why));
    if (test.minimized_input) {
      details.append(element("p", "mini-label", "MINIMIZED INPUT"));
      details.append(element("pre", "input-preview", test.minimized_input));
    }
    (test.comparisons || []).forEach((comparison) => {
      const pair = element("div", "output-pair");
      pair.append(outputBox("Reference", comparison.intended));
      pair.append(outputBox(comparison.candidate_name || "Candidate", comparison.candidate));
      details.append(pair);
    });
    details.append(element("pre", "input-preview", test.input));
    results.append(details);
  });
  if (report.report_url) {
    const link = $("#report-link");
    link.href = report.report_url;
    reportLinkWrap.hidden = false;
  }
}

function outputBox(label, result) {
  const box = element("div", "output-box");
  box.append(element("span", "output-label", `${label} · ${result.status}`));
  box.append(element("pre", "output-text", result.stdout || result.stderr || "(no output)"));
  return box;
}

async function runAction(button, label, action) {
  button.disabled = true;
  setActivity(`${label}…`, "working");
  try {
    await action();
    setActivity(`${label} complete. All processing stayed local.`, "done");
  } catch (error) {
    clearResults();
    results.append(element("div", "error-card", error.message));
    setActivity(error.message, "error");
  } finally {
    button.disabled = false;
  }
}

$("#analyze-button").addEventListener("click", (event) => runAction(event.currentTarget, "Analysis", async () => {
  const analysis = await post("/api/analyze", { problem: readProblem(false) });
  showAnalysis(analysis);
}));

$("#generate-button").addEventListener("click", (event) => runAction(event.currentTarget, "Generation", async () => {
  const result = await post("/api/generate", {
    problem: readProblem(false), seed: Number($("#seed").value), count: Number($("#case-count").value)
  });
  showTests(result.tests || []);
}));

$("#validate-button").addEventListener("click", (event) => runAction(event.currentTarget, "Validation", async () => {
  const report = await post("/api/validate", {
    problem: readProblem(true), seed: Number($("#seed").value), count: Number($("#case-count").value),
    minimize: $("#minimize-failures").checked, remember_solution: $("#remember-solution").checked
  });
  showReport(report);
}));

$("#draft-button").addEventListener("click", (event) => runAction(event.currentTarget, "Problem draft", async () => {
  const result = await post("/api/problems/generate", {
    topic: $("#draft-topic").value, seed: Number($("#seed").value)
  });
  problemEditor.value = JSON.stringify(result.problem, null, 2);
  const solution = result.problem.intended;
  if (solution && typeof solution === "object") {
    $("#language").value = solution.language;
    referenceEditor.value = solution.code || "";
  }
  candidateEditor.value = "";
  clearResults();
  const card = element("section", "result-card");
  card.append(element("p", "eyebrow", "DRAFT — REVIEW BEFORE USE"));
  card.append(element("h3", "result-title", result.problem.title));
  card.append(element("p", "why-text", result.explanation));
  card.append(element("p", "hint", `Generated by ${result.provider}; based on ${result.based_on.length} locally remembered reference(s).`));
  if (result.model_suggestion) card.append(element("pre", "input-preview", result.model_suggestion));
  results.append(card);
}));

document.querySelectorAll("textarea").forEach((editor) => {
  editor.addEventListener("keydown", (event) => {
    if (event.key === "Tab") {
      event.preventDefault();
      const start = editor.selectionStart;
      const end = editor.selectionEnd;
      editor.setRangeText("  ", start, end, "end");
    }
  });
});

fetch("/api/health").then((response) => response.json()).then((health) => {
  $("#service-status").textContent = `Local engine ready · ${health.model}`;
}).catch(() => {
  $("#service-status").textContent = "Local engine unavailable";
});
