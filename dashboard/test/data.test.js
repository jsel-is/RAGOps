import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { answerTimes, buildRows, FILTERS, filterRows, flagOutcome, histogram, searchOutcome } from "../src/renderer/data.js";

const load = (name) => JSON.parse(readFileSync(new URL(`../../demo/${name}`, import.meta.url), "utf8"));
const search = load("evaluation_report.json");
const answers = load("answer_evaluation.json");

test("search outcomes match the report's own failure analysis", () => {
  const rows = buildRows(search, answers);
  const count = (outcome) => rows.filter((row) => row.outcome === outcome).length;
  assert.equal(count("found"), search.error_analysis.correct);
  assert.equal(count("found") + count("section") + count("missed"), search.configuration.answerable_questions);
  assert.equal(count("none"), search.configuration.unanswerable_questions);
});

test("answer outcomes match the report's rates", () => {
  const rows = buildRows(search, answers);
  const count = (flag) => rows.filter((row) => row.flag === flag).length;
  assert.equal(count("detected") / answers.unanswerable_scored, answers.missing_evidence_detection_rate);
  assert.equal(count("falseAlarm") / answers.answerable_scored, answers.false_alarm_rate);
});

test("both reports join into one row per question", () => {
  const rows = buildRows(search, answers);
  assert.equal(rows.length, search.per_query.length);
  assert.ok(rows.every((row) => row.search && row.answer));
  assert.equal(buildRows(null, answers).length, answers.per_question.length);
  assert.deepEqual(buildRows(null, null), []);
});

test("each outcome is classified", () => {
  const query = (fields) => ({ answerable: true, hit_at_5: false, retrieved: [], ...fields });
  assert.equal(searchOutcome(query({ hit_at_5: true })), "found");
  assert.equal(searchOutcome(query({ retrieved: [{ source_relevant: true }] })), "section");
  assert.equal(searchOutcome(query({})), "missed");
  assert.equal(searchOutcome(query({ answerable: false })), "none");
  assert.equal(flagOutcome({ answerable: true, flagged: null, error: "timed out" }), "failed");
  assert.equal(flagOutcome({ answerable: false, flagged: false }), "undetected");
});

test("filters combine with text search", () => {
  const rows = buildRows(search, answers);
  assert.equal(filterRows(rows, "unanswerable", "").length, 10);
  assert.ok(filterRows(rows, "attention", "").every(FILTERS.attention.test));
  assert.equal(filterRows(rows, "unanswerable", "  ON-CALL ").length, 1);
});

test("histogram keeps every answer, including the slowest", () => {
  const times = answerTimes(answers);
  for (const values of [times, [0], [10], [5, 103.5], [2400]]) {
    const bins = histogram(values);
    assert.equal(bins.reduce((sum, bin) => sum + bin.count, 0), values.length);
    assert.ok(bins.length <= 14);
  }
  assert.deepEqual(histogram([]), []);
});
