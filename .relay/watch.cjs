const { watch } = require("chokidar"),
  { execFileSync } = require("child_process"),
  path = require("path"),
  fs = require("fs");
const git = (...a) => execFileSync("git", a, { encoding: "utf8" }).trim();
process.chdir(git("rev-parse", "--show-toplevel"));
const lock = path.join(
  git("rev-parse", "--absolute-git-dir"),
  "relay-watch.pid",
);
if (fs.existsSync(lock)) {
  const pid = Number(fs.readFileSync(lock, "utf8"));
  if (pid > 1)
    try {
      process.kill(pid, 0);
      process.exit(0);
    } catch (e) {
      if (e.code !== "ESRCH") throw e;
    }
  fs.unlinkSync(lock);
}
fs.writeFileSync(lock, String(process.pid), { flag: "wx" });
process.on("exit", () => {
  if (
    fs.existsSync(lock) &&
    fs.readFileSync(lock, "utf8") === String(process.pid)
  )
    fs.unlinkSync(lock);
});
let timer, idle;
function capture() {
  try {
    process.stdout.write(
      execFileSync("python3", [
        path.join(__dirname, "memory.py"),
        "checkpoint",
      ]),
    );
  } catch (e) {
    console.error(e.message);
  }
  clearTimeout(idle);
  idle = setTimeout(() => process.exit(), 1200000);
}
const watcher = watch(".", {
  usePolling: true,
  interval: 900,
  ignoreInitial: true,
  followSymlinks: false,
  ignored:
    /(^|\/)(\.git|\.relay|node_modules|\.venv|__pycache__|dist|coverage)(\/|$)/,
});
watcher.on("ready", capture).on("all", () => {
  clearTimeout(timer);
  timer = setTimeout(capture, 450);
});
for (const s of ["SIGINT", "SIGTERM"])
  process.on(s, () => {
    capture();
    process.exit();
  });
