import { answerTimes, histogram } from "./data.js";
import { h, s, tip } from "./dom.js";

const percent = (value) => `${Math.round(value * 100)}%`;

function card(title, subtitle, body, columns, rows) {
  return h(
    "figure",
    { class: "card" },
    h("figcaption", {}, h("h2", {}, title), h("p", { class: "muted" }, subtitle)),
    body,
    h(
      "details",
      {},
      h("summary", {}, "Show as table"),
      h(
        "table",
        { class: "plain" },
        h("thead", {}, h("tr", {}, columns.map((column) => h("th", { scope: "col" }, column)))),
        h("tbody", {}, rows.map((row) => h("tr", {}, row.map((cell) => h("td", {}, String(cell)))))),
      ),
    ),
  );
}

const legend = (items) =>
  h("div", { class: "legend" }, items.map(([className, label]) => h("span", {}, h("i", { class: className }), label)));

/** Right file vs right section, with the CI limit where there is one. */
export function searchChart(search) {
  const metrics = search.aggregate_metrics;
  const limits = Object.fromEntries(search.threshold_results.map((item) => [item.name, item.threshold]));
  const groups = [
    ["First result", "hit_rate_at_1"],
    ["In the top 5", "hit_rate_at_5"],
    ["Recall at 5", "recall_at_5"],
    ["MRR", "mrr"],
  ];
  const series = [
    ["source", "Right file", "fill-1"],
    ["chunk", "Right section", "fill-2"],
  ];
  const [width, left, right, group, bar] = [520, 92, 44, 52, 16];
  const plot = width - left - right;
  const height = groups.length * group + 24;
  const x = (value) => left + value * plot;
  const svg = s("svg", { viewBox: `0 0 ${width} ${height}`, class: "chart" });

  for (const tick of [0, 0.25, 0.5, 0.75, 1]) {
    svg.append(
      s("line", { x1: x(tick), x2: x(tick), y1: 0, y2: height - 22, class: "grid" }),
      s("text", { x: x(tick), y: height - 6, "text-anchor": "middle", class: "axis" }, percent(tick)),
    );
  }
  const rows = [];
  groups.forEach(([label, key], index) => {
    const top = index * group + 8;
    svg.append(s("text", { x: left - 10, y: top + bar + 5, "text-anchor": "end", class: "label" }, label));
    series.forEach(([prefix, name, className], offset) => {
      const value = metrics[`${prefix}_${key}`];
      const limit = limits[`${prefix}_${key}`];
      const y = top + offset * (bar + 2);
      const end = x(value);
      rows.push([`${label}, ${name.toLowerCase()}`, percent(value), limit == null ? "–" : percent(limit)]);
      const notes = [name, ...(limit == null ? [] : [`CI limit ${percent(limit)}`])];
      svg.append(
        s(
          "g",
          { class: "mark", ...tip(`${label}: ${percent(value)}`, ...notes) },
          s("rect", { x: left, y: y - 1, width: plot + right, height: bar + 2, class: "hit" }),
          s("path", {
            d: `M${left} ${y}H${end - 4}q4 0 4 4V${y + bar - 4}q0 4 -4 4H${left}Z`,
            class: className,
          }),
          limit != null && s("line", { x1: x(limit), x2: x(limit), y1: y - 1, y2: y + bar + 1, class: "limit" }),
          s("text", { x: end + 6, y: y + bar - 4, class: "value" }, percent(value)),
        ),
      );
    });
  });
  return card(
    "Does search find the right evidence?",
    `${search.configuration.answerable_questions} questions that the documents can answer`,
    h("div", {}, legend([["fill-1", "Right file"], ["fill-2", "Right section"], ["limit-key", "CI limit"]]), svg),
    ["Measure", "Result", "CI limit"],
    rows,
  );
}

export function timeChart(answers) {
  const bins = histogram(answerTimes(answers));
  const [width, height, left, bottom, top] = [520, 232, 34, 38, 18];
  const plotWidth = width - left - 8;
  const plotHeight = height - bottom - top;
  const most = Math.max(...bins.map((bin) => bin.count));
  const step = most > 20 ? 10 : most > 10 ? 5 : most > 4 ? 2 : 1;
  const max = Math.ceil(most / step) * step;
  const slot = plotWidth / bins.length;
  const bar = Math.min(24, slot - 2);
  const y = (count) => top + plotHeight - (count / max) * plotHeight;
  const svg = s("svg", { viewBox: `0 0 ${width} ${height}`, class: "chart" });

  for (let tick = 0; tick <= max; tick += step) {
    svg.append(
      s("line", { x1: left, x2: width - 8, y1: y(tick), y2: y(tick), class: "grid" }),
      s("text", { x: left - 8, y: y(tick) + 4, "text-anchor": "end", class: "axis" }, String(tick)),
    );
  }
  bins.forEach((bin, index) => {
    const start = left + index * slot;
    const x = start + (slot - bar) / 2;
    const questions = `${bin.count} ${bin.count === 1 ? "question" : "questions"}`;
    const radius = Math.min(4, y(0) - y(bin.count));
    svg.append(s("text", { x: start, y: height - 20, "text-anchor": "middle", class: "axis" }, String(bin.from)));
    if (!bin.count) return;
    svg.append(
      s(
        "g",
        { class: "mark", ...tip(questions, `${bin.from} to ${bin.to} seconds`) },
        s("rect", { x: start, y: top, width: slot, height: plotHeight, class: "hit" }),
        s("path", {
          d: `M${x} ${y(0)}V${y(bin.count) + radius}q0 -${radius} ${radius} -${radius}h${bar - 2 * radius}q${radius} 0 ${radius} ${radius}V${y(0)}Z`,
          class: "fill-1",
        }),
        bin.count === most && s("text", { x: x + bar / 2, y: y(bin.count) - 6, "text-anchor": "middle", class: "value" }, String(bin.count)),
      ),
    );
  });
  svg.append(
    s("text", { x: width - 8, y: height - 20, "text-anchor": "middle", class: "axis" }, String(bins.at(-1).to)),
    s("text", { x: left + plotWidth / 2, y: height - 3, "text-anchor": "middle", class: "axis" }, "Seconds per answer"),
  );
  return card(
    "How long do answers take?",
    `Number of questions by answer time, ${answers.model} on the computer that ran it`,
    svg,
    ["Seconds", "Questions"],
    bins.map((bin) => [`${bin.from} to ${bin.to}`, bin.count]),
  );
}
