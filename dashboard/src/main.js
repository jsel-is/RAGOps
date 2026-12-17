import { app, BrowserWindow, ipcMain, nativeTheme } from "electron";
import { existsSync } from "node:fs";
import { mkdir, readFile, rename, rm } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { loadSettings, startJob } from "./runner.js";

const here = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(here, "..", "..");
const runsDir = path.join(app.getPath("userData"), "runs");
const SAVED = {
  search: path.join(repo, "demo", "evaluation_report.json"),
  answers: path.join(repo, "demo", "answer_evaluation.json"),
};

let window = null;
let job = null;

const runFile = (name) => path.join(runsDir, `${name}.json`);

async function readJson(file) {
  return existsSync(file) ? JSON.parse(await readFile(file, "utf8")) : null;
}

async function loadResults() {
  return {
    saved: { search: await readJson(SAVED.search), answers: await readJson(SAVED.answers) },
    latest: { search: await readJson(runFile("search")), answers: await readJson(runFile("answers")) },
  };
}

async function getJson(url) {
  const response = await fetch(url, { signal: AbortSignal.timeout(2000) });
  return response.ok ? response.json() : null;
}

async function checkServices() {
  const settings = loadSettings(repo);
  const [collections, collection, tags] = await Promise.all([
    getJson(`${settings.qdrantUrl}/collections`).catch(() => null),
    getJson(`${settings.qdrantUrl}/collections/${settings.collection}`).catch(() => null),
    getJson(`${settings.ollamaUrl}/api/tags`).catch(() => null),
  ]);
  return {
    qdrant: Boolean(collections),
    chunks: collection?.result?.points_count ?? 0,
    ollama: Boolean(tags),
    model: settings.model,
    modelReady: Boolean(tags?.models?.some((item) => item.name === settings.model || item.name === `${settings.model}:latest`)),
  };
}

async function run(name) {
  if (job) return { ok: false, message: "Another run is in progress." };
  await mkdir(runsDir, { recursive: true });
  // Write to a temporary file, so a cancelled run never replaces a good result.
  const partial = path.join(runsDir, `${name}.partial.json`);
  await rm(partial, { force: true });
  job = startJob(name, {
    repo,
    output: partial,
    onProgress: (progress) => window?.webContents.send("run:progress", progress),
  });
  try {
    const result = await job.finished;
    if (result.ok && name !== "prepare") {
      if (!existsSync(partial)) return { ok: false, message: "The evaluation produced no results." };
      await rename(partial, runFile(name));
    }
    return result;
  } finally {
    job = null;
  }
}

function createWindow() {
  window = new BrowserWindow({
    width: 1200,
    height: 880,
    minWidth: 820,
    minHeight: 560,
    title: "RAGOps evaluation",
    backgroundColor: nativeTheme.shouldUseDarkColors ? "#111111" : "#f7f7f7",
    webPreferences: { preload: path.join(here, "preload.cjs"), contextIsolation: true, sandbox: true, nodeIntegration: false },
  });
  // The window only ever shows local files.
  window.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
  window.webContents.on("will-navigate", (event) => event.preventDefault());
  window.on("closed", () => {
    window = null;
    job?.cancel();
  });
  window.loadFile(path.join(here, "renderer", "index.html"));
}

ipcMain.handle("results:load", loadResults);
ipcMain.handle("services:check", checkServices);
ipcMain.handle("run:start", (_event, name) => run(name));
ipcMain.handle("run:cancel", () => job?.cancel());

app.whenReady().then(() => {
  createWindow();
  app.on("activate", () => BrowserWindow.getAllWindows().length || createWindow());
});
app.on("window-all-closed", () => process.platform !== "darwin" && app.quit());
app.on("before-quit", () => job?.cancel());
