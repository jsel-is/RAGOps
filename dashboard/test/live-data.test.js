import assert from "node:assert/strict";
import test from "node:test";
import { axis, runs } from "../src/renderer/line-chart.js";
import { addSample, averageSeconds, increase, isRagops, lastMinute, parseMetrics, snapshot, totals, WINDOW_MS } from "../src/renderer/live-data.js";

const TEXT = `# HELP ragops_request_count_total Total HTTP requests
# TYPE ragops_request_count_total counter
ragops_request_count_total{endpoint="/ask",method="POST",status="200"} 3.0
ragops_request_count_total{endpoint="/ask",method="POST",status="503"} 1.0
ragops_request_count_total{endpoint="/search",method="POST",status="200"} 2.0
ragops_request_count_total{endpoint="/health",method="GET",status="200"} 9.0
ragops_request_latency_seconds_count{endpoint="/ask",method="POST"} 4.0
ragops_generation_duration_seconds_sum 2.4e+01
ragops_generation_duration_seconds_count 3.0
ragops_embedding_duration_seconds_sum 0.05
`;

test("metrics are read from the Prometheus format", () => {
  const values = snapshot(TEXT);
  assert.deepEqual([values.ask, values.search, values.failed], [4, 2, 1]);
  // The failed question is left out of the answer time.
  assert.deepEqual([values.answerSeconds, values.answerCount], [24, 3]);
  assert.equal(values.embedSeconds, 0.05);
  assert.equal(values.queryCount, 0);
  assert.equal(parseMetrics('m{a="x\\"}",b="2"} 1')[0].labels.b, "2");
  assert.ok(isRagops(TEXT));
  assert.ok(!isRagops("<html>another app</html>"));
});

const at = (seconds, ask) => ({ time: seconds * 1000, values: ask === null ? null : { ask, sum: ask * 8, count: ask } });

test("the first scrape is a baseline, not new traffic", () => {
  assert.equal(increase([at(0, 100), at(5, 103)], "ask", -Infinity, Infinity), 3);
});

test("a restart does not lose or invent requests", () => {
  assert.equal(increase([at(0, 100), at(5, null), at(10, 2), at(15, 3)], "ask", -Infinity, Infinity), 3);
  // The API was only unreachable for a moment, and kept its counters.
  assert.equal(increase([at(0, 100), at(5, null), at(10, 101)], "ask", -Infinity, Infinity), 1);
});

test("rates cover one minute and stop while the API is down", () => {
  const samples = [at(0, 0), at(5, 4), at(64, 5), at(66, 5), at(70, null)];
  assert.deepEqual(lastMinute(samples, "ask").map((point) => point.value), [0, 4, 5, 1, null]);
});

test("averages are empty when nothing finished", () => {
  const samples = [at(0, 0), at(5, 2), at(90, 2)];
  assert.deepEqual(averageSeconds(samples, "sum", "count").map((point) => point.value), [null, 8, null]);
});

test("totals cover the whole window, and old samples are dropped", () => {
  const values = (ask) => ({ ask, search: 1, failed: 0, answerSeconds: ask * 6, answerCount: ask });
  const samples = [{ time: 0, values: values(1) }, { time: 5, values: values(3) }];
  assert.deepEqual(totals(samples), { requests: 2, failed: 0, answerSeconds: 6 });
  assert.equal(totals([]).answerSeconds, null);
  assert.equal(addSample(samples, { time: WINDOW_MS + 1, values: null }).length, 2);
});

test("the axis uses round steps that fit the data", () => {
  assert.deepEqual(axis(3, 4), { step: 1, max: 4 });
  assert.deepEqual(axis(0, 4), { step: 1, max: 4 });
  assert.deepEqual(axis(23, 4), { step: 10, max: 30 });
  for (const value of [0.4, 4.1, 7, 12.5, 99, 100, 1234]) {
    const { step, max } = axis(value, 0.1);
    assert.ok(max >= value && max / step <= 4.0001, `${value}: ${step} ${max}`);
  }
});

test("lines break where there is no data", () => {
  const points = [1, null, 2, 3, null].map((value, time) => ({ time, value }));
  assert.deepEqual(runs(points).map((run) => run.map((point) => point.value)), [[1], [2, 3]]);
});
