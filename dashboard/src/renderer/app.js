import { renderAnswer } from "./answer.js";
import { searchChart, timeChart } from "./charts.js";
import { answerTimes, buildRows, FILTERS, filterRows, FLAGS, mean, OUTCOMES } from "./data.js";
import { h, status } from "./dom.js";
import { createLive } from "./live.js";

const $ = (id) => document.getElementById(id);
const state = { tab: "evaluation", results: null, view: "saved", services: null, job: null, notice: null, filter: "all", text: "", selected: null };

const JOB_LABELS = { search: "Testing search", answers: "Testing answers", prepare: "Starting Qdrant and loading documents", api: "Starting the API" };
const date = (value) => new Date(value).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });

/** The chosen results. A latest run of one kind is shown beside the saved other kind. */
function current() {
  const { saved, latest } = state.results;
  if (state.view === "saved") return saved;
  return { search: latest.search ?? saved.search, answers: latest.answers ?? saved.answers };
}

function segmented(container, options, selected, choose) {
  container.replaceChildren(
    ...options.map(([value, label]) =>
      h("button", { type: "button", "aria-pressed": String(value === selected), onclick: () => choose(value) }, label),
    ),
  );
}

function renderHeader() {
  const { search, answers } = current();
  const { latest } = state.results;
  const parts = [];
  if (search) parts.push(`Search tested ${date(search.timestamp)}`);
  if (answers) parts.push(`Answers tested ${date(answers.timestamp)} with ${answers.model}`);
  const evaluation = state.tab === "evaluation";
  segmented($("tabs"), [["evaluation", "Evaluation"], ["live", "Live"]], state.tab, (tab) => {
    state.tab = tab;
    render();
  });
  $("evaluation").hidden = !evaluation;
  $("live").hidden = evaluation;
  $("evaluation-actions").hidden = !evaluation;
  $("source").textContent = evaluation ? parts.join(" · ") || "No results yet" : "What the running API is doing, updated every 5 seconds";
  $("results-choice").hidden = !latest.search && !latest.answers;
  segmented($("results-choice"), [["saved", "Saved in repo"], ["latest", "Latest run"]], state.view, (view) => {
    state.view = view;
    render();
  });
  const services = state.services;
  const searchReady = Boolean(services?.qdrant && services.chunks);
  $("run-search").disabled = Boolean(state.job) || !searchReady;
  $("run-answers").disabled = Boolean(state.job) || !searchReady || !services.modelReady;
}

function renderServices() {
  const services = state.services;
  if (!services) return $("services").replaceChildren(h("span", { class: "muted" }, "Checking services…"));
  const ready = (ok, yes, no) => status(ok ? { label: yes, status: "good", icon: "✓" } : { label: no, status: "warning", icon: "!" });
  const model = !services.ollama
    ? "Ollama is not running. Open the Ollama app."
    : `Model missing. Run: ollama pull ${services.model}`;
  $("services").replaceChildren(
    services.qdrant && services.chunks
      ? ready(true, `Qdrant ready, ${services.chunks} chunks`)
      : ready(false, "", services.qdrant ? "Qdrant has no documents" : "Qdrant is not running"),
    !(services.qdrant && services.chunks) &&
      h("button", { type: "button", class: "small", disabled: Boolean(state.job), onclick: () => start("prepare") }, "Start Qdrant and load documents"),
    ready(services.modelReady, `Ollama ready, ${services.model}`, model),
  );
  // replaceChildren turns `false` into text, so drop it.
  for (const node of [...$("services").childNodes]) if (node.nodeType === Node.TEXT_NODE) node.remove();
}

function renderRun() {
  const box = $("run");
  box.hidden = !state.job && !state.notice;
  if (state.job) {
    const { name, progress } = state.job;
    const question = progress && state.questions.get(progress.questionId);
    box.className = "running";
    box.replaceChildren(
      h("strong", {}, JOB_LABELS[name]),
      h("progress", progress ? { max: progress.total, value: progress.done } : {}),
      h("span", { class: "muted grow" }, progress ? `${progress.done} of ${progress.total}${question ? ` · ${question}` : ""}` : "Starting…"),
      ...(name === "api" ? [] : [h("button", { type: "button", class: "small", onclick: () => window.ragops.cancel() }, "Cancel")]),
    );
  } else if (state.notice) {
    box.className = `notice ${state.notice.kind}`;
    box.replaceChildren(
      h("span", { class: "grow" }, state.notice.text),
      h("button", { type: "button", class: "small", onclick: () => ((state.notice = null), renderRun()) }, "Dismiss"),
    );
  }
}

function tile(label, value, note, mark) {
  return h("div", { class: "card tile" }, h("div", { class: "muted" }, label), h("div", { class: "figure" }, value), note && h("div", { class: "note" }, mark ? status({ ...mark, label: note }) : note));
}

function renderTiles({ search, answers }) {
  const tiles = [];
  if (search) {
    const checks = search.threshold_results;
    const passed = checks.filter((check) => check.passed).length;
    tiles.push(
      tile("Search checks", `${passed} of ${checks.length}`, search.overall_pass ? "All limits met" : "Below the CI limit",
        search.overall_pass ? { status: "good", icon: "✓" } : { status: "critical", icon: "✕" }),
    );
  }
  if (answers) {
    const detected = Math.round(answers.missing_evidence_detection_rate * answers.unanswerable_scored);
    const alarms = Math.round(answers.false_alarm_rate * answers.answerable_scored);
    const times = answerTimes(answers);
    tiles.push(
      tile("Missing evidence detected", `${detected} of ${answers.unanswerable_scored}`, "Higher is better"),
      tile("False alarms", `${alarms} of ${answers.answerable_scored}`, "Lower is better"),
      tile("Average answer time", times.length ? `${mean(times).toFixed(1)} s` : "–",
        answers.errors ? `${answers.errors} failed` : times.length && `Slowest ${Math.max(...times).toFixed(1)} s`,
        answers.errors ? { status: "critical", icon: "✕" } : null),
    );
  }
  $("tiles").replaceChildren(...tiles);
}

function renderCharts({ search, answers }) {
  $("charts").replaceChildren(
    search ? searchChart(search) : h("div", { class: "card empty" }, "No search results yet. Choose Test search."),
    answerTimes(answers).length ? timeChart(answers) : h("div", { class: "card empty" }, "No answer results yet. Choose Test answers."),
  );
}

function renderTable(all) {
  const rows = filterRows(all, state.filter, state.text);
  segmented(
    $("filter"),
    Object.entries(FILTERS).map(([key, { label, test }]) => [key, `${label} (${all.filter(test).length})`]),
    state.filter,
    (filter) => {
      state.filter = filter;
      renderQuestions();
    },
  );
  if (!rows.some((row) => row.id === state.selected)) state.selected = rows[0]?.id ?? null;
  const select = (id) => {
    state.selected = id;
    renderQuestions();
    document.querySelector("#table button[aria-current]")?.focus();
  };
  $("table").replaceChildren(
    h("thead", {}, h("tr", {}, ["Question", "Search", "Answer", "Time"].map((name) => h("th", { scope: "col" }, name)))),
    h(
      "tbody",
      {},
      rows.length
        ? rows.map((row) =>
            h(
              "tr",
              { class: row.id === state.selected ? "selected" : null, onclick: () => select(row.id) },
              h("td", {}, h("button", { type: "button", class: "link", "aria-current": row.id === state.selected ? "true" : null }, row.question)),
              h("td", {}, row.outcome ? status(OUTCOMES[row.outcome]) : "–"),
              h("td", {}, row.flag ? status(FLAGS[row.flag]) : "–"),
              h("td", { class: "number" }, row.answer ? `${row.answer.seconds.toFixed(1)} s` : "–"),
            ),
          )
        : h("tr", {}, h("td", { colspan: 4, class: "empty" }, "No questions match.")),
    ),
  );
  return rows.find((row) => row.id === state.selected);
}

function renderDetail(row) {
  if (!row) return $("detail").replaceChildren(h("p", { class: "muted" }, "Select a question to see its answer and sources."));
  const { search, answer } = row;
  const expected = search?.expected_chunks ?? [];
  const found = new Set(search?.retrieved.filter((item) => item.chunk_relevant).map((item) => item.logical_id));
  const missing = expected.filter((id) => ![...found].some((chunk) => chunk === id || chunk.startsWith(`${id}-part`)));
  $("detail").replaceChildren(
    h("h3", {}, row.question),
    ...(answer
      ? [
          h("div", { class: "answer" }, renderAnswer(answer.answer ?? answer.error)),
          row.flag === "answered" && h("p", { class: "muted caveat" }, "Not graded for correctness. Compare it with the sources."),
        ].filter(Boolean)
      : []),
    ...(search
      ? [
          h("h4", {}, "Sources found by search"),
          search.retrieved.length
            ? h(
                "ol",
                { class: "sources" },
                search.retrieved.map((item) =>
                  h(
                    "li",
                    {},
                    h("span", { class: "muted number" }, `S${item.rank} `),
                    h("span", { class: "path" }, item.logical_id),
                    h("span", { class: "muted number" }, item.score.toFixed(2)),
                    item.chunk_relevant && status({ label: "Expected", status: "good", icon: "✓" }),
                  ),
                ),
              )
            : h("p", { class: "muted" }, "Nothing was similar enough."),
          missing.length ? h("h4", {}, found.size ? "Also expected, not found" : "Expected, not found") : "",
          missing.length ? h("ul", { class: "sources" }, missing.map((id) => h("li", {}, h("span", { class: "path" }, id)))) : "",
        ]
      : []),
  );
  $("detail").scrollTop = 0;
}

function renderQuestions() {
  const { search, answers } = current();
  const rows = buildRows(search, answers);
  state.questions = new Map(rows.map((row) => [row.id, row.question]));
  renderDetail(renderTable(rows));
}

function render() {
  renderHeader();
  renderServices();
  const results = current();
  renderTiles(results);
  renderCharts(results);
  renderQuestions();
  renderRun();
  live.render();
}

async function refreshServices() {
  state.services = await window.ragops.checkServices();
  renderHeader();
  renderServices();
}

/** Start whatever is missing, then the API. */
async function startEverything() {
  await refreshServices();
  if (!state.services.qdrant || !state.services.chunks) {
    await start("prepare");
    if (state.notice.kind !== "good") return;
  }
  state.job = { name: "api", progress: null };
  state.notice = null;
  render();
  const result = await window.ragops.startApi();
  state.job = null;
  state.notice = result.ok ? null : { kind: "critical", text: result.message };
  await refreshServices();
  render();
}

async function start(name) {
  state.job = { name, progress: null };
  state.notice = null;
  render();
  const result = await window.ragops.run(name);
  state.job = null;
  if (result.ok) {
    state.results = await window.ragops.loadResults();
    if (name !== "prepare") state.view = "latest";
  }
  state.notice = result.ok
    ? { kind: "good", text: name === "prepare" ? "Documents loaded." : "Finished. Showing the latest run." }
    : { kind: result.cancelled ? "" : "critical", text: result.cancelled ? "Cancelled. Earlier results are unchanged." : result.message };
  render();
  await refreshServices();
}

$("run-search").addEventListener("click", () => start("search"));
$("run-answers").addEventListener("click", () => start("answers"));
$("search-text").addEventListener("input", (event) => {
  state.text = event.target.value;
  renderQuestions();
});
window.ragops.onProgress((progress) => {
  if (!state.job) return;
  state.job.progress = progress;
  renderRun();
});
window.addEventListener("focus", () => state.job || refreshServices());

const live = createLive($("live"), { startEverything, isBusy: () => Boolean(state.job), services: () => state.services });
window.ragops.onSamples((update) => {
  live.update(update);
  if (state.tab === "live" && !state.job) refreshServices();
});

state.results = await window.ragops.loadResults();
render();
live.update(await window.ragops.getLive());
await refreshServices();
