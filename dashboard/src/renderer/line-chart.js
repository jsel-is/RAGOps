import { h, s } from "./dom.js";

const [WIDTH, HEIGHT, LEFT, RIGHT, TOP, BOTTOM] = [520, 190, 58, 14, 10, 24];
const PLOT_WIDTH = WIDTH - LEFT - RIGHT;
const PLOT_HEIGHT = HEIGHT - TOP - BOTTOM;
const clock = (time, seconds) =>
  new Date(time).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", ...(seconds && { second: "2-digit" }) });

/** The smallest round axis maximum above the data, with its tick step. */
export function axis(max, minimum) {
  const top = Math.max(max, minimum);
  const power = 10 ** Math.floor(Math.log10(top / 4));
  const step = [1, 2, 2.5, 5, 10].map((factor) => factor * power).find((size) => size * 4 >= top);
  return { step, max: step * Math.ceil(top / step - 1e-9) };
}

/** Split points into runs without gaps. */
export function runs(points) {
  const result = [];
  let run = [];
  for (const point of points) {
    if (point.value !== null) run.push(point);
    else if (run.length) result.push(run), (run = []);
  }
  return run.length ? [...result, run] : result;
}

/**
 * A time series panel. The element stays in place between updates, so the
 * crosshair, keyboard focus and open table survive each refresh.
 */
export function lineChart({ title, subtitle, series, format, minimum }) {
  let data = [];
  let now = 0;
  let range = 1;
  let cursor = null; // the time under the crosshair
  let scale = { step: 1, max: 1 };
  const x = (time) => LEFT + PLOT_WIDTH * (1 - (now - time) / range);
  const y = (value) => TOP + PLOT_HEIGHT * (1 - value / scale.max);

  const svg = s("svg", { viewBox: `0 0 ${WIDTH} ${HEIGHT}`, class: "chart live-chart", tabindex: 0, role: "img" });
  const readout = h("div", { class: "readout muted" });
  const body = h("tbody");
  const element = h(
    "figure",
    { class: "card" },
    h("figcaption", {}, h("h2", {}, title), h("p", { class: "muted" }, subtitle)),
    readout,
    svg,
    h("details", {}, h("summary", {}, "Show as table"),
      h("table", { class: "plain" }, h("thead", {}, h("tr", {}, ["Time", ...series.map((item) => item.label)].map((name) => h("th", { scope: "col" }, name)))), body)),
  );

  const times = () => data[0]?.map((point) => point.time) ?? [];
  const at = (time) => data.map((points) => points.find((point) => point.time === time)?.value ?? null);
  const text = (value) => (value === null ? "–" : format(value));

  function drawReadout() {
    const time = cursor ?? times().at(-1);
    const values = time ? at(time) : series.map(() => null);
    readout.replaceChildren(
      h("span", { class: "number" }, cursor ? clock(cursor, true) : "Now"),
      ...series.map((item, index) =>
        h("span", {}, h("i", { class: `key ${item.className}` }), h("strong", { class: "number" }, text(values[index])), ` ${item.label}`),
      ),
    );
  }

  function draw() {
    const largest = Math.max(0, ...data.flat().map((point) => point.value ?? 0));
    scale = axis(largest, minimum);
    const marks = [];
    for (let tick = 0; tick <= scale.max + 1e-9; tick += scale.step) {
      marks.push(
        s("line", { x1: LEFT, x2: WIDTH - RIGHT, y1: y(tick), y2: y(tick), class: "grid" }),
        s("text", { x: LEFT - 8, y: y(tick) + 4, "text-anchor": "end", class: "axis" }, format(tick)),
      );
    }
    for (const part of [1, 2 / 3, 1 / 3, 0]) {
      const time = now - part * range;
      const anchor = part === 0 ? "end" : part === 1 ? "start" : "middle";
      marks.push(s("text", { x: x(time), y: HEIGHT - 4, "text-anchor": anchor, class: "axis" }, part ? clock(time, range % 180_000 !== 0) : "Now"));
    }
    data.forEach((points, index) => {
      const { className } = series[index];
      for (const run of runs(points)) {
        if (run.length > 1) marks.push(s("polyline", { points: run.map((point) => `${x(point.time)},${y(point.value)}`).join(" "), class: `line ${className}` }));
        else marks.push(s("circle", { cx: x(run[0].time), cy: y(run[0].value), r: 2, class: className }));
      }
    });
    if (cursor !== null) {
      marks.push(s("line", { x1: x(cursor), x2: x(cursor), y1: TOP, y2: TOP + PLOT_HEIGHT, class: "crosshair" }));
      at(cursor).forEach((value, index) => {
        if (value !== null) marks.push(s("circle", { cx: x(cursor), cy: y(value), r: 4, class: `dot ${series[index].className}` }));
      });
    }
    svg.replaceChildren(...marks);
    svg.setAttribute("aria-label", `${title}. Now: ${series.map((item, index) => `${item.label} ${text(data[index]?.at(-1)?.value ?? null)}`).join(", ")}`);
    drawReadout();
  }

  function moveTo(time) {
    cursor = time;
    draw();
  }
  svg.addEventListener("pointermove", (event) => {
    const box = svg.getBoundingClientRect();
    const position = ((event.clientX - box.left) / box.width) * WIDTH;
    const nearest = times().reduce((best, time) => (best === null || Math.abs(x(time) - position) < Math.abs(x(best) - position) ? time : best), null);
    moveTo(nearest);
  });
  svg.addEventListener("pointerleave", () => moveTo(null));
  svg.addEventListener("blur", () => moveTo(null));
  svg.addEventListener("keydown", (event) => {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (!step || !times().length) return;
    event.preventDefault();
    const all = times();
    const index = cursor === null ? all.length : all.indexOf(cursor);
    moveTo(all[Math.min(all.length - 1, Math.max(0, index + step))]);
  });

  return {
    element,
    update(next, time, rangeMs) {
      now = time;
      range = rangeMs;
      data = next.map((points) => points.filter((point) => point.time >= now - range));
      if (cursor !== null && !times().includes(cursor)) cursor = null;
      draw();
      // About one row per minute, newest first.
      const rows = times().filter((_, index, all) => (all.length - 1 - index) % 12 === 0).reverse();
      body.replaceChildren(...rows.map((row) => h("tr", {}, [clock(row, true), ...at(row).map(text)].map((cell) => h("td", {}, cell)))));
    },
  };
}
