import assert from "node:assert/strict";
import { chmodSync, mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";
import { loadSettings, parseEnv, parseProgress, startJob } from "../src/runner.js";

/** A repo whose "python" is a shell script, so no real evaluation runs. */
function fakeRepo(script) {
  const repo = mkdtempSync(path.join(tmpdir(), "ragops-"));
  mkdirSync(path.join(repo, ".venv", "bin"), { recursive: true });
  const python = path.join(repo, ".venv", "bin", "python");
  writeFileSync(python, `#!/bin/sh\n${script}\n`);
  chmodSync(python, 0o755);
  return repo;
}
const run = (name, script, onProgress = () => {}) => startJob(name, { repo: fakeRepo(script), output: "out.json", onProgress });

test("progress lines are parsed and other lines ignored", () => {
  assert.deepEqual(parseProgress("[12/53] max-replicas-001 answerable=True flagged=False 6.1s "), {
    done: 12,
    total: 53,
    questionId: "max-replicas-001",
  });
  assert.equal(parseProgress("Loading weights: 100%"), null);
});

test("progress is reported while the evaluation runs", async () => {
  const seen = [];
  const job = run("answers", 'echo "[1/2] a x" >&2; echo "[2/2] b x" >&2', (progress) => seen.push(progress.done));
  assert.deepEqual(await job.finished, { ok: true });
  assert.deepEqual(seen, [1, 2]);
});

test("a failed quality check is still a result, but a crash is not", async () => {
  assert.equal((await run("search", "exit 1").finished).ok, true);
  assert.deepEqual(await run("answers", "echo 'Cannot reach Qdrant' >&2; exit 1").finished, {
    ok: false,
    message: "Cannot reach Qdrant",
  });
});

test("a run can be cancelled", async () => {
  const job = run("answers", "exec sleep 30");
  setTimeout(() => job.cancel(), 100);
  assert.deepEqual(await job.finished, { ok: false, cancelled: true });
});

test("only known jobs can start", () => {
  assert.throws(() => startJob("rm -rf", { repo: "/", output: "" }), /Unknown job/);
  assert.throws(() => startJob("constructor", { repo: "/", output: "" }), /Unknown job/);
});

test("a missing Python environment is explained", async () => {
  const result = await startJob("search", { repo: "/nonexistent", output: "", onProgress() {} }).finished;
  assert.match(result.message, /make install/);
});

test("settings come from the environment, then .env, then defaults", () => {
  const repo = fakeRepo("");
  writeFileSync(path.join(repo, ".env"), '# comment\nOLLAMA_MODEL="other:1b"\nQDRANT_URL=http://file:1\n');
  const settings = loadSettings(repo, { QDRANT_URL: "http://env:2" });
  assert.equal(settings.model, "other:1b");
  assert.equal(settings.qdrantUrl, "http://env:2");
  assert.equal(settings.ollamaUrl, "http://localhost:11434");
  assert.deepEqual(parseEnv("#A=1\nB = 2"), { B: "2" });
});
