import { renderAnswer } from "./answer.js";
import { h, status } from "./dom.js";
import { lineChart } from "./line-chart.js";
import { averageSeconds, lastMinute, totals } from "./live-data.js";

const count = (value) => String(Math.round(value * 10) / 10);
const seconds = (value) => `${Math.round(value * 10) / 10} s`;
const milliseconds = (value) => (value >= 1000 ? seconds(value / 1000) : `${Math.round(value * 10) / 10} ms`);
const toMs = (points) => points.map(({ time, value }) => ({ time, value: value === null ? null : value * 1000 }));

const PANELS = [
  {
    options: {
      title: "Requests",
      subtitle: "In the last minute",
      series: [{ label: "Ask", className: "series-1" }, { label: "Search", className: "series-2" }],
      format: count,
      minimum: 4,
    },
    data: (samples) => [lastMinute(samples, "ask"), lastMinute(samples, "search")],
  },
  {
    options: {
      title: "Answer time",
      subtitle: "Average LLM time for answers finished in the last minute",
      series: [{ label: "LLM", className: "series-1" }],
      format: seconds,
      minimum: 4,
    },
    data: (samples) => [averageSeconds(samples, "answerSeconds", "answerCount")],
  },
  {
    options: {
      title: "Search time",
      subtitle: "Average steps before the LLM, in the last minute",
      series: [{ label: "Turn question into vector", className: "series-1" }, { label: "Find in Qdrant", className: "series-2" }],
      format: milliseconds,
      minimum: 20,
    },
    data: (samples) => [toMs(averageSeconds(samples, "embedSeconds", "embedCount")), toMs(averageSeconds(samples, "querySeconds", "queryCount"))],
  },
  {
    options: {
      title: "Failed requests",
      subtitle: "Server errors in the last minute",
      series: [{ label: "Failed", className: "series-1" }],
      format: count,
      minimum: 4,
    },
    data: (samples) => [lastMinute(samples, "failed")],
  },
];

const RANGES = [3, 15];

const tile = (label, value, note) =>
  h("div", { class: "card tile" }, h("div", { class: "muted" }, label), h("div", { class: "figure" }, value), h("div", { class: "note" }, note));

export function createLive(container, { startEverything, isBusy, services }) {
  let live = { samples: [], startedHere: false };
  let asking = false;
  let minutes = RANGES[0];

  const bar = h("section", { class: "api-bar", "aria-label": "API" });
  const input = h("input", { type: "text", maxlength: 500, "aria-label": "Question", placeholder: "Why did the inference worker oscillate?" });
  const button = h("button", { type: "submit", class: "primary" }, "Ask");
  const result = h("div", { class: "ask-result", "aria-live": "polite" });
  const form = h("form", { class: "ask", onsubmit: ask }, input, button);
  const tiles = h("section", { class: "tiles", "aria-label": "Totals" });
  const charts = PANELS.map((panel) => lineChart(panel.options));
  container.replaceChildren(
    bar,
    tiles,
    h("section", { class: "card ask-card" }, h("h2", {}, "Ask a question"), h("p", { class: "muted" }, "Sends a real request, so you can watch it in the charts."), form, result),
    h("section", { class: "charts", "aria-label": "Live charts" }, charts.map((chart) => chart.element)),
  );

  const isUp = () => Boolean(live.samples.at(-1)?.values);

  async function ask(event) {
    event.preventDefault();
    if (asking) return;
    asking = true;
    render();
    result.replaceChildren(h("p", { class: "muted" }, "Waiting for the answer…"));
    const reply = await window.ragops.ask(input.value || input.placeholder);
    asking = false;
    render();
    if (!reply.ok) return result.replaceChildren(h("p", {}, status({ label: reply.message, status: "critical", icon: "✕" })));
    result.replaceChildren(
      h("p", { class: "muted" }, `${reply.seconds.toFixed(1)} seconds`),
      ...(reply.missingEvidence ? [status({ label: "The documents may not contain the answer", status: "warning", icon: "!" })] : []),
      h("div", { class: "answer" }, renderAnswer(reply.answer)),
      h("h4", {}, "Sources"),
      h("ol", { class: "sources" }, reply.sources.map((source) => h("li", {}, h("span", { class: "muted" }, `${source.label} `), source.source))),
    );
  }

  function render() {
    const up = isUp();
    const { samples } = live;
    bar.replaceChildren(
      status(up ? { label: "API running", status: "good", icon: "✓" } : { label: "API is not running", status: "warning", icon: "!" }),
      ...(up
        ? live.startedHere
          ? [h("button", { type: "button", class: "small", onclick: () => window.ragops.stopApi() }, "Stop API")]
          : []
        : [h("button", { type: "button", class: "primary", disabled: isBusy(), onclick: startEverything }, "Start everything")]),
      h("div", { class: "segmented range", role: "group", "aria-label": "Time range" }, RANGES.map((value) =>
        h("button", { type: "button", "aria-pressed": String(value === minutes), onclick: () => ((minutes = value), render()) }, `Last ${value} min`),
      )),
    );
    button.disabled = asking || !up || !services()?.modelReady;
    button.textContent = asking ? "Asking…" : "Ask";

    const now = samples.at(-1)?.time ?? Date.now();
    const range = minutes * 60_000;
    const note = `Last ${minutes} minutes`;
    const { requests, failed, answerSeconds } = totals(samples, now - range);
    tiles.replaceChildren(
      tile("Requests", String(requests), note),
      tile("Failed", String(failed), note),
      tile("Average answer time", answerSeconds === null ? "–" : `${answerSeconds.toFixed(1)} s`, note),
    );
    charts.forEach((chart, index) => chart.update(PANELS[index].data(samples), now, range));
  }

  return {
    render,
    update(next) {
      live = next;
      render();
    },
  };
}
