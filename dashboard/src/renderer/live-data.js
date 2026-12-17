// Reads the API's Prometheus metrics and turns them into chart series, the way
// PromQL's increase() does. Pure functions, shared by the app and the tests.

export const WINDOW_MS = 15 * 60_000;
export const RATE_MS = 60_000;

/** Parse the Prometheus text format into [{ name, labels, value }]. */
export function parseMetrics(text) {
  const samples = [];
  for (const line of text.split("\n")) {
    const match = /^([a-zA-Z_:][\w:]*)(?:\{(.*)\})? (\S+)/.exec(line);
    if (!match) continue;
    const labels = {};
    for (const [, key, value] of (match[2] ?? "").matchAll(/(\w+)="((?:[^"\\]|\\.)*)"/g)) labels[key] = value;
    samples.push({ name: match[1], labels, value: Number(match[3]) });
  }
  return samples;
}

export const isRagops = (text) => /^ragops_request_count_total|^# TYPE ragops_request_count/m.test(text);

/** The counters the charts need, from one scrape. */
export function snapshot(text) {
  const metrics = parseMetrics(text);
  const sum = (name, test = () => true) =>
    metrics.filter((item) => item.name === name && test(item.labels)).reduce((total, item) => total + item.value, 0);
  const requests = (test) => sum("ragops_request_count_total", test);
  return {
    ask: requests((labels) => labels.endpoint === "/ask"),
    search: requests((labels) => labels.endpoint === "/search"),
    failed: requests((labels) => labels.status.startsWith("5")),
    // Only finished answers. Request latency would include failures, which are
    // fast and would make answers look quicker than they are.
    answerSeconds: sum("ragops_generation_duration_seconds_sum"),
    answerCount: sum("ragops_generation_duration_seconds_count"),
    embedSeconds: sum("ragops_embedding_duration_seconds_sum"),
    embedCount: sum("ragops_embedding_duration_seconds_count"),
    querySeconds: sum("ragops_vector_query_duration_seconds_sum"),
    queryCount: sum("ragops_vector_query_duration_seconds_count"),
  };
}

/**
 * Growth of a counter between two times. Counters restart at zero with the API,
 * so a drop means everything since then is new. The first scrape is only a baseline.
 */
export function increase(samples, key, from, to) {
  let total = 0;
  let previous = null;
  for (const { time, values } of samples) {
    if (time > to) break;
    if (!values) continue;
    if (previous !== null && time > from) total += values[key] >= previous ? values[key] - previous : values[key];
    previous = values[key];
  }
  return total;
}

/** Events in the last minute, at each scrape. Null while the API was down. */
export const lastMinute = (samples, key) =>
  samples.map(({ time, values }) => ({ time, value: values ? increase(samples, key, time - RATE_MS, time) : null }));

/** Average duration over the last minute, at each scrape. Null when nothing finished. */
export const averageSeconds = (samples, sumKey, countKey) =>
  samples.map(({ time, values }) => {
    const count = values ? increase(samples, countKey, time - RATE_MS, time) : 0;
    return { time, value: count ? increase(samples, sumKey, time - RATE_MS, time) / count : null };
  });

export function totals(samples, from = -Infinity) {
  const all = (key) => increase(samples, key, from, Infinity);
  const requests = all("ask") + all("search");
  const answers = all("answerCount");
  return { requests, failed: all("failed"), answerSeconds: answers ? all("answerSeconds") / answers : null };
}

/** Add a scrape and drop the ones older than the window. */
export function addSample(samples, sample) {
  return [...samples.filter(({ time }) => time > sample.time - WINDOW_MS), sample];
}
