// Turns the evaluation JSON into what the screens need. Metrics are read from
// the reports, never recalculated here.

export const OUTCOMES = {
  found: { label: "Right section found", status: "good", icon: "✓" },
  section: { label: "Right file, wrong section", status: "warning", icon: "!" },
  missed: { label: "Right file not found", status: "critical", icon: "✕" },
  none: { label: "No answer in documents", status: "neutral", icon: "–" },
};

export const FLAGS = {
  // Neutral, because answers are not graded for correctness.
  answered: { label: "Answered", status: "neutral", icon: "✓" },
  detected: { label: "Missing evidence detected", status: "good", icon: "✓" },
  falseAlarm: { label: "False alarm", status: "warning", icon: "!" },
  undetected: { label: "Missing evidence not detected", status: "critical", icon: "✕" },
  failed: { label: "Generation failed", status: "critical", icon: "✕" },
};

export function searchOutcome(query) {
  if (!query.answerable) return "none";
  if (query.hit_at_5) return "found";
  return query.retrieved.some((item) => item.source_relevant) ? "section" : "missed";
}

export function flagOutcome(answer) {
  if (answer.error) return "failed";
  if (answer.answerable) return answer.flagged ? "falseAlarm" : "answered";
  return answer.flagged ? "detected" : "undetected";
}

/** One row per question, joined by id. Either report may be missing. */
export function buildRows(search, answers) {
  const rows = new Map();
  const row = (item) => {
    if (!rows.has(item.question_id)) {
      rows.set(item.question_id, { id: item.question_id, question: item.question, answerable: item.answerable });
    }
    return rows.get(item.question_id);
  };
  for (const query of search?.per_query ?? []) {
    Object.assign(row(query), { search: query, outcome: searchOutcome(query) });
  }
  for (const answer of answers?.per_question ?? []) {
    Object.assign(row(answer), { answer, flag: flagOutcome(answer) });
  }
  return [...rows.values()];
}

export const FILTERS = {
  all: { label: "All questions", test: () => true },
  attention: {
    label: "Needs attention",
    test: (row) =>
      ["section", "missed"].includes(row.outcome) || ["falseAlarm", "undetected", "failed"].includes(row.flag),
  },
  unanswerable: { label: "No answer in documents", test: (row) => !row.answerable },
};

export function filterRows(rows, filter, text) {
  const needle = text.trim().toLowerCase();
  return rows.filter((row) => FILTERS[filter].test(row) && row.question.toLowerCase().includes(needle));
}

/** Count values into equal-width bins from 0 to past the maximum. */
export function histogram(values, maxBins = 14) {
  if (!values.length) return [];
  const max = Math.max(...values);
  const width = [1, 2, 5, 10, 20, 50, 100, 200, 500].find((step) => max / step < maxBins) ?? 1000;
  const bins = Array.from({ length: Math.floor(max / width) + 1 }, (_, index) => ({
    from: index * width,
    to: (index + 1) * width,
    count: 0,
  }));
  for (const value of values) bins[Math.floor(value / width)].count += 1;
  return bins;
}

export function answerTimes(answers) {
  return (answers?.per_question ?? []).filter((item) => !item.error).map((item) => item.seconds);
}

export const mean = (values) => values.reduce((sum, value) => sum + value, 0) / values.length;
