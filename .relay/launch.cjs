const { execFileSync, spawn, spawnSync } = require("node:child_process");
const path = require("node:path"),
  fs = require("node:fs");
const git = (...a) => execFileSync("git", a, { encoding: "utf8" }).trim();
process.chdir(git("rev-parse", "--show-toplevel"));
const meta = git("rev-parse", "--absolute-git-dir");
if (!fs.existsSync(path.join(__dirname, "node_modules/madge"))) {
  execFileSync(
    "npm",
    [
      "ci",
      "--prefix",
      __dirname,
      "--ignore-scripts",
      "--no-audit",
      "--no-fund",
    ],
    { stdio: ["ignore", 2, 2] },
  );
}
const run = (cmd, file, ...args) =>
  spawnSync(cmd, [path.join(__dirname, file), ...args], { stdio: "inherit" })
    .status ?? 1;
if (process.env.RELAY_PROVIDER === "codex") {
  const code = run("python3", "codex-quota.py");
  if (code === 5) process.exit(5);
  if (code) console.error("Codex quota unknown. Checkpoint regularly.");
}
if (process.env.RELAY_WATCH !== "0") {
  const log = fs.openSync(path.join(meta, "relay-watcher.log"), "w", 0o600);
  const worker = spawn(process.execPath, [path.join(__dirname, "watch.cjs")], {
    detached: true,
    stdio: ["ignore", "ignore", log],
  });
  worker.unref();
  fs.closeSync(log);
}
process.exitCode = run(process.execPath, "start.cjs", ...process.argv.slice(2));
