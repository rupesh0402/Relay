const fs = require("fs"),
  path = require("path"),
  { execFileSync } = require("child_process");
const { pipeline } = require("@huggingface/transformers");
const hash = (s) =>
  require("crypto").createHash("sha256").update(s).digest("hex");
async function search(query, exclude) {
  const notes = JSON.parse(
    execFileSync("python3", [path.join(__dirname, "memory.py"), "notes"], {
      maxBuffer: 32000000,
    }),
  );
  const seen = new Set([exclude]);
  const rows = notes.filter((n) => !seen.has(n.task) && seen.add(n.task));
  if (!rows.length) return [];
  const file = path.join(
    execFileSync("git", ["rev-parse", "--absolute-git-dir"], {
      encoding: "utf8",
    }).trim(),
    "relay-minilm.json",
  );
  const cache = fs.existsSync(file) ? JSON.parse(fs.readFileSync(file)) : {},
    updated = {};
  const model = await pipeline(
    "feature-extraction",
    "Xenova/all-MiniLM-L6-v2",
    { dtype: "q8", cache_dir: path.join(__dirname, "node_modules/.cache") },
  );
  const embed = async (s) =>
    Array.from((await model(s, { pooling: "mean", normalize: true })).data);
  const q = await embed(query);
  const hits = [];
  for (const r of rows) {
    const text = [r.goal, r.decision, r.done]
      .filter(Boolean)
      .join(" ")
      .slice(0, 1200);
    const id = hash(text),
      v = (updated[id] = cache[id] || (await embed(text)));
    hits.push({
      task: r.task,
      score: +v.reduce((s, x, i) => s + x * q[i], 0).toFixed(3),
      hint: (r.decision || r.done).slice(0, 160),
    });
  }
  const tmp = file + "." + process.pid;
  fs.writeFileSync(tmp, JSON.stringify(updated), { flag: "wx", mode: 0o600 });
  fs.renameSync(tmp, file);
  return hits.sort((a, b) => b.score - a.score).slice(0, 3);
}
module.exports = search;
if (require.main === module)
  search(process.argv.slice(2).join(" "))
    .then((x) => console.log(JSON.stringify(x)))
    .catch((e) => {
      console.error(e.message);
      process.exitCode = 1;
    });
