// Starts the project's own evaluation commands. The window can only ask for a
// name from JOBS, so it can never run an arbitrary command.
import { spawn } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";

export const JOBS = {
  search: {
    steps: (python, output) => [[python, ["-m", "app.evaluation.runner", "--output-json", output]]],
    // Exit code 1 means a check failed, which is a result rather than an error.
    okCodes: [0, 1],
  },
  answers: {
    steps: (python, output) => [[python, ["-m", "app.evaluation.answers", "--output-json", output]]],
    okCodes: [0],
  },
  prepare: {
    steps: (python) => [
      ["docker", ["compose", "up", "--detach", "--wait", "qdrant"]],
      [python, ["-m", "app.ingestion.cli"]],
    ],
    okCodes: [0],
  },
};

/** Parse "[12/53] question-id answerable=True ..." from the answer evaluation. */
export function parseProgress(line) {
  const match = /^\[(\d+)\/(\d+)\] (\S+)/.exec(line);
  return match && { done: Number(match[1]), total: Number(match[2]), questionId: match[3] };
}

/** Read KEY=value lines, ignoring comments. */
export function parseEnv(text) {
  const values = {};
  for (const line of text.split("\n")) {
    const match = /^\s*([A-Z0-9_]+)\s*=\s*(.*?)\s*$/.exec(line);
    if (match) values[match[1]] = match[2].replace(/^(["'])(.*)\1$/, "$2");
  }
  return values;
}

/** Same precedence as the Python settings: environment, then .env, then defaults. */
export function loadSettings(repo, environment = process.env) {
  const file = path.join(repo, ".env");
  const values = { ...(existsSync(file) ? parseEnv(readFileSync(file, "utf8")) : {}), ...environment };
  return {
    qdrantUrl: values.QDRANT_URL || "http://localhost:6333",
    collection: values.QDRANT_COLLECTION || "ragops_documents",
    ollamaUrl: values.OLLAMA_URL || "http://localhost:11434",
    model: values.OLLAMA_MODEL || "qwen3:4b",
    apiUrl: values.RAGOPS_API_URL || "http://localhost:8000",
  };
}

const pythonPath = (repo) => path.join(repo, ".venv", "bin", "python");
const NO_PYTHON = "Python environment not found. Run: python3.12 -m venv .venv && make install";

/**
 * Start the API and wait until isReady() is true. Returns { ready, stop() }, where
 * ready resolves to { ok, message }. onExit runs if it stops after it was ready.
 */
export function startApi({ repo, url, isReady, onExit, timeoutMs = 60_000 }) {
  const python = pythonPath(repo);
  if (!existsSync(python)) return { ready: Promise.resolve({ ok: false, message: NO_PYTHON }), stop() {} };
  const port = new URL(url).port || "80";
  const child = spawn(python, ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", port], {
    cwd: repo,
    stdio: ["ignore", "ignore", "pipe"],
  });
  let lastLine = "";
  let running = true;
  let started = false;
  child.stderr.setEncoding("utf8");
  child.stderr.on("data", (data) => (lastLine = data.trim().split("\n").findLast((line) => /error/i.test(line)) ?? lastLine));
  const stopped = () => {
    if (running && started) onExit();
    running = false;
  };
  child.on("error", (error) => ((lastLine = error.message), stopped()));
  child.on("close", stopped);

  const ready = (async () => {
    const deadline = Date.now() + timeoutMs;
    while (running && Date.now() < deadline) {
      if (await isReady()) {
        started = running;
        if (started) return { ok: true };
      }
      await new Promise((resolve) => setTimeout(resolve, 300));
    }
    child.kill();
    return { ok: false, message: lastLine || "The API did not start in time." };
  })();
  return { ready, stop: () => child.kill() };
}

/** Run a job. Returns { finished: Promise<{ok, cancelled, message}>, cancel() }. */
export function startJob(name, { repo, output, onProgress }) {
  if (!Object.hasOwn(JOBS, name)) throw new Error(`Unknown job: ${name}`);
  const python = pythonPath(repo);
  let child = null;
  let cancelled = false;

  const runStep = ([command, args]) =>
    new Promise((resolve) => {
      const tail = [];
      let buffer = "";
      child = spawn(command, args, { cwd: repo, stdio: ["ignore", "ignore", "pipe"] });
      child.stderr.setEncoding("utf8");
      child.stderr.on("data", (data) => {
        const lines = (buffer + data).split("\n");
        buffer = lines.pop();
        for (const line of lines) {
          const progress = parseProgress(line);
          if (progress) onProgress(progress);
          else if (line.trim()) tail.push(line.trim());
          if (tail.length > 8) tail.shift();
        }
      });
      child.on("error", (error) => resolve({ code: -1, tail: [error.message] }));
      child.on("close", (code) => resolve({ code, tail: buffer.trim() ? [...tail, buffer.trim()] : tail }));
    });

  const finished = (async () => {
    if (!existsSync(python)) {
      return { ok: false, message: NO_PYTHON };
    }
    for (const step of JOBS[name].steps(python, output)) {
      if (cancelled) break;
      const { code, tail } = await runStep(step);
      if (!cancelled && !JOBS[name].okCodes.includes(code)) {
        return { ok: false, message: tail.at(-1) || `Stopped with exit code ${code}` };
      }
    }
    return cancelled ? { ok: false, cancelled: true } : { ok: true };
  })();

  return {
    finished,
    cancel() {
      cancelled = true;
      child?.kill();
    },
  };
}
