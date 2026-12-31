const fs = require("node:fs"),
  path = require("node:path"),
  os = require("node:os");
const assert = require("node:assert/strict");
const { countTokens } = require("gpt-tokenizer/encoding/o200k_base");
const cwd = fs.mkdtempSync(path.join(os.tmpdir(), "relay-"));
const run = (cmd, ...args) =>
  require("node:child_process").execFileSync(cmd, args, {
    cwd,
    encoding: "utf8",
  });
const write = (f, s) => fs.writeFileSync(path.join(cwd, f), s);
const start = () => run("node", path.join(__dirname, "start.cjs"));
try {
  run("git", "init", "-q");
  fs.copyFileSync(
    path.join(__dirname, "../relay.py"),
    path.join(cwd, "relay.py"),
  );
  assert.equal(JSON.parse(start()).snapshot, null);
  write("price.ts", "export const price=1");
  write("cart.ts", "import {price} from './price'; export const total=price*2");
  write("checkout.ts", "import {total} from './cart'; console.log(total)");
  run(
    "python3",
    "relay.py",
    "save",
    "billing",
    "--source",
    "one",
    "--goal",
    "fix",
    "--done",
    "x ".repeat(2000),
    "--next",
    "check",
    "--files",
    "price.ts",
  );
  write("price.ts", "export const price=2");
  process.env.RELAY_BUDGET = "256";
  const data = start(),
    o = JSON.parse(data);
  console.log(data, countTokens(data));
  assert.equal(o.task, "billing");
  assert.deepEqual(o.evidence, [["price.ts", "changed"]]);
  assert.equal(o.downstream, 2);
  assert.deepEqual(o.consumers, [
    ["cart.ts", "price.ts"],
    ["checkout.ts", "cart.ts"],
  ]);
  assert(o.omitted && countTokens(data) <= 256);
} finally {
  fs.rmSync(cwd, { recursive: true, force: true });
}
