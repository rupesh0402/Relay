"use strict";
const fs = require("node:fs");
const path = require("node:path");
const { execFileSync } = require("node:child_process");
const madge = require("madge");
const { countTokens } = require("gpt-tokenizer/encoding/o200k_base");
const run = (cmd, ...args) =>
  execFileSync(cmd, args, { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
const git = (...args) => run("git", ...args);
const encode = JSON.stringify;
const detail = process.env.RELAY_DETAIL === "1";
const limit = Number(process.env.RELAY_BUDGET || (detail ? 1200 : 384));
const allowed = (file) => {
  try {
    return (
      fs.lstatSync(file).isFile() &&
      fs.realpathSync(file) === path.resolve(file)
    );
  } catch {
    return false;
  }
};
async function main() {
  if (!Number.isInteger(limit) || limit < 256)
    throw Error("RELAY_BUDGET must be at least 256");
  process.chdir(git("rev-parse", "--show-toplevel").trim());
  const [state, note] = run(
    "python3",
    "relay.py",
    "resume",
    "--",
    ...process.argv.slice(2),
  )
    .trim()
    .split("\n")
    .map((line) => JSON.parse(line));
  const all = git("ls-files", "-co", "--exclude-standard", "-z")
    .split("\0")
    .filter(
      (f) =>
        !/(^|\/)(\.relay|node_modules|dist|build|coverage)\//.test(f) &&
        allowed(f),
    );
  const files = all.filter((f) => /\.[cm]?[jt]sx?$/.test(f));
  const paths = new Set(files.map((f) => path.resolve(f)));
  const graph = await madge(files.length ? files : {}, {
    baseDir: process.cwd(),
    dependencyFilter: (f) => paths.has(path.resolve(f)),
    tsConfig: allowed("tsconfig.json") ? path.resolve("tsconfig.json") : null,
  });
  const edges = graph.obj();
  const errors = require("./graph.cjs")(all, edges);
  const cache = path.join(
    git("rev-parse", "--absolute-git-dir").trim(),
    "relay-graph.json",
  );
  const tmp = cache + "." + process.pid;
  fs.writeFileSync(tmp, encode({ edges, errors, warnings: graph.warnings() }), {
    flag: "wx",
    mode: 0o600,
  });
  fs.renameSync(tmp, cache);
  const reverse = new Map();
  for (const [from, deps] of Object.entries(edges))
    for (const dep of deps) {
      if (!reverse.has(dep)) reverse.set(dep, []);
      reverse.get(dep).push(from);
    }
  const stateInfo = JSON.parse(
    run("python3", path.join(__dirname, "memory.py"), "latest"),
  );
  const focus = Object.keys(note?.reported.files || {});
  if (!focus.length && stateInfo.auto) focus.push(...stateInfo.auto.paths);

  const seen = new Set(focus),
    queue = [...focus],
    hits = [];
  for (const file of queue)
    for (const caller of reverse.get(file) || []) {
      if (seen.has(caller)) continue;
      seen.add(caller);
      queue.push(caller);
      hits.push([caller, file]);
    }
  const out = {
    snapshot: note?.id ?? null,
    task: note?.reported.task ?? null,
    dirty: state.total,
    parseErrors: errors.length,
    modules: Object.keys(edges).length,
    skipped: graph.warnings().skipped.length,
    downstream: hits.length,
    omitted: true,
  };
  const fits = () => countTokens(encode(out) + "\n") <= limit;
  if (!fits())
    throw Error("Task ID exceeds budget. Run python3 relay.py resume");
  let omitted = state.total > state.worktree.length;
  function add(k, v) {
    if (v == null) return;
    out[k] = v;
    if (!fits()) {
      delete out[k];
      omitted = true;
    }
  }
  add("quota", stateInfo.quota);
  if (note) {
    if (note.reported.observed) {
      const stale=Object.values(note.reported.files).some(v=>v!=="unchanged");
      add("observed", stale ? "stale: rerun check" : note.reported.observed);
    }
    for (const k of [
      "goal",
      "next",
      "unknown",
      "checks",
      "decision",
      "done",
      "source",
    ])
      add(k, note.reported[k]);
    if (detail) {
      add("head", note.reported.head);
      add("utc", note.utc);
    }
  }
  function list(k, items) {
    if (!items.length) return;
    out[k] = [];
    for (const item of items) {
      out[k].push(item);
      if (!fits()) {
        out[k].pop();
        omitted = true;
        break;
      }
    }
    if (!out[k].length) delete out[k];
  }
  list("evidence", Object.entries(note?.reported.files || {}));
  add("auto", stateInfo.auto);
  if (note && process.env.RELAY_SEMANTIC !== "0") {
    try {
      const found = await require("./search.cjs")(
        note.reported.goal,
        note.reported.task,
      );
      list(
        "related",
        found.filter((x) => x.score >= 0.35),
      );
    } catch (e) {
      add("semantic", "unavailable");
    }
  }
  list("consumers", detail ? hits : hits.slice(0, 3));
  if (!detail && hits.length > 3) out.moreConsumers = hits.length - 3;
  if (!fits()) delete out.moreConsumers;
  list("worktree", state.worktree);
  if (detail)
    list(
      "imports",
      focus.flatMap((f) => (edges[f] || []).map((d) => [f, d])),
    );
  out.omitted = omitted;
  if (!fits()) out.omitted = true;
  process.stdout.write(encode(out) + "\n");
}
main().catch((e) => {
  console.error(e.message);
  process.exitCode = 1;
});
