const ast = require("@ast-grep/napi"),
  fs = require("fs"),
  path = require("path").posix;
const langs = { py: "python", java: "java", go: "go" };
const read = (f) => fs.readFileSync(f, "utf8");
const index = (map, k, v) => map.set(k, [...(map.get(k) || []), v]);
module.exports = function extend(files, edges) {
  const modules = new Map(),
    packages = new Map(),
    trees = [],
    errors = [];
  ast.registerDynamicLanguage(
    Object.fromEntries(
      Object.values(langs).map((l) => [l, require("@ast-grep/lang-" + l)]),
    ),
  );
  for (const f of files) {
    const lang = langs[f.split(".").pop()];
    if (!lang) continue;
    const root = ast.parse(lang, read(f)).root();
    const find = (kind) =>
      root.findAll({ rule: { kind } }).map((n) => n.text());
    if (root.find({ rule: { kind: "ERROR" } })) errors.push(f);
    edges[f] = [];
    trees.push({ f, lang, find });
    if (lang === "python") {
      const key = f.replace(/(\/__init__)?\.py$/, "").replaceAll("/", ".");
      index(modules, key, f);
      if (key.startsWith("src.")) index(modules, key.slice(4), f);
    } else if (lang === "java") {
      const pkg = (find("package_declaration")[0] || "").replace(
        /^package\s+|;$/g,
        "",
      );
      index(packages, pkg, f);
      index(modules, pkg + "." + path.basename(f, ".java"), f);
    } else index(packages, path.dirname(f), f);
  }
  for (const { f, lang, find } of trees) {
    const deps = new Set();
    const add = (k, map = modules) => {
      for (const d of map.get(k) || []) if (d !== f) deps.add(d);
    };
    if (lang === "python") {
      for (const line of find("import_statement"))
        for (const part of line.slice(7).split(","))
          add(part.trim().split(/\s/)[0]);
      for (const line of find("import_from_statement")) {
        const m = line.match(/^from\s+([.\w]+)\s+import\s+([\s\S]+)/);
        if (!m) continue;
        let base = m[1],
          n = base.match(/^\.*/)[0].length;
        if (n)
          base = [...f.split("/").slice(0, -n), base.slice(n)]
            .filter(Boolean)
            .join(".");
        add(base);
        for (const part of m[2].replace(/#[^\n]*|[()]/g, "").split(","))
          add(base + "." + part.trim().split(/\s/)[0]);
      }
    } else if (lang === "java") {
      for (const line of find("import_declaration")) {
        const key = line.replace(/^import\s+(static\s+)?|;$/g, "");
        if (line.includes("static "))
          add(key.split(".").slice(0, -1).join("."));
        else if (key.endsWith(".*")) add(key.slice(0, -2), packages);
        else add(key);
      }
    } else {
      for (const spec of find("import_spec")) {
        const key = spec.match(/["`]([^"`]+)["`]/)?.[1];
        if (key)
          for (const dir of packages.keys())
            if (dir !== "." && (key === dir || key.endsWith("/" + dir)))
              add(dir, packages);
      }
    }
    edges[f] = [...deps];
  }
  return errors;
};
