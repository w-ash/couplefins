/**
 * Keeps the dev fixture route out of production. `pnpm check` runs it twice:
 *
 *   node e2e/check-dev-route.ts src    no file the build can take (every file in src outside
 *                                      src/dev and the tests, and index.html) reaches a dev
 *                                      folder by an import, export, require, CSS @import,
 *                                      HTML src or href, or an import.meta.glob that matches
 *                                      a file in src/dev; except App.tsx's one registration
 *                                      gated by import.meta.env.DEV
 *   node e2e/check-dev-route.ts dist   the build holds no dev module: no chunk's source map
 *                                      lists a file in src/dev, and no chunk carries the dev
 *                                      marker or a scenario's name. The build must write
 *                                      source maps (`vite build --sourcemap hidden`).
 */
import { readdirSync, readFileSync } from "node:fs";
import { dirname, join, matchesGlob, relative, resolve } from "node:path";
import { DEV_MARKER, SCENARIOS } from "../src/dev/home-scenarios.ts";

const DEV = resolve("src/dev");

/** An import, export, require or CSS @import of a module path with a `dev` segment. */
const DEV_IMPORT =
  /(?:\bfrom|\bimport|\brequire)\s*\(?\s*["'`][^"'`]*\/dev(?:\/[^"'`]*)?["'`]/g;
/** An HTML attribute naming a path with a `dev` segment. */
const DEV_ATTRIBUTE = /\b(?:src|href)\s*=\s*["'][^"']*\/dev(?:\/[^"']*)?["']/g;
/** An import.meta.glob call, with its pattern or list of patterns. */
const GLOB =
  /import\.meta\.glob\s*(?:<[^>]*>)?\s*\(\s*(\[[^\]]*\]|["'`][^"'`]*["'`])/g;
/** App.tsx's registration, the one way in. */
const GATED =
  /import\.meta\.env\.DEV\s*\?\s*lazyPage\(\s*\(\)\s*=>\s*import\(\s*"\.\/dev\/DevHome"\s*\)/;

function files(dir: string): string[] {
  return readdirSync(dir, { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile())
    .map((entry) => join(entry.parentPath, entry.name));
}

const inDev = (path: string) => !relative(DEV, resolve(path)).startsWith("..");

/** The import.meta.glob calls in `text` with a pattern that, from `path`, matches a file in src/dev. */
function devGlobs(path: string, text: string, devFiles: string[]): string[] {
  return [...text.matchAll(GLOB)]
    .filter(([, patterns]) =>
      [...patterns.matchAll(/["'`]([^"'`]+)["'`]/g)]
        .map(([, pattern]) => pattern)
        .filter((pattern) => !pattern.startsWith("!"))
        .map((pattern) =>
          pattern.startsWith("@/")
            ? resolve("src", pattern.slice(2))
            : pattern.startsWith("/")
              ? resolve(pattern.slice(1))
              : resolve(dirname(path), pattern),
        )
        .some((glob) => devFiles.some((file) => matchesGlob(file, glob))),
    )
    .map(([call]) => call);
}

function leaksInSource(): string[] {
  const all = files("src");
  const devFiles = all.filter(inDev).map((path) => resolve(path));
  const taken = all.filter(
    (path) => !inDev(path) && !/\.test\.[^/]+$/.test(path),
  );
  return [...taken, "index.html"].flatMap((path) => {
    const text = readFileSync(path, "utf8");
    const found = [
      ...(text.match(DEV_IMPORT) ?? []),
      ...(text.match(DEV_ATTRIBUTE) ?? []),
      ...devGlobs(path, text, devFiles),
    ];
    const allowed =
      path === join("src", "App.tsx") && found.length === 1 && GATED.test(text)
        ? 1
        : 0;
    return found.slice(allowed).map((hit) => `${path}: ${hit}`);
  });
}

function leaksInBuild(): string[] {
  const all = files("dist");
  const maps = new Set(all.filter((path) => path.endsWith(".map")));
  const built = all.filter((path) => !maps.has(path));
  // A chunk the bundler compiles from modules has a map; one with none (its runtime) holds no module.
  const unmapped =
    maps.size === 0
      ? ["dist: no source maps; build with --sourcemap hidden"]
      : [];
  const fromDev = [...maps].flatMap((map) => {
    const { sources = [] } = JSON.parse(readFileSync(map, "utf8")) as {
      sources?: string[];
    };
    return sources
      .filter((source) => inDev(join(dirname(map), source)))
      .map((source) => `${map}: ${source}`);
  });
  const names = [DEV_MARKER, ...Object.keys(SCENARIOS)];
  const named = built.flatMap((path) => {
    const text = readFileSync(path, "utf8");
    return names
      .filter((name) => text.includes(name))
      .map((name) => `${path}: ${name}`);
  });
  return [...unmapped, ...fromDev, ...named];
}

const where = process.argv[2];
if (where !== "src" && where !== "dist") {
  console.error("Usage: node e2e/check-dev-route.ts src|dist");
  process.exit(2);
}
const leaks = where === "src" ? leaksInSource() : leaksInBuild();
if (leaks.length > 0) {
  console.error(
    where === "src"
      ? "Production code reaches the dev fixture route outside its gated registration:"
      : "The production build holds dev fixture code:",
  );
  for (const leak of leaks) console.error(`  ${leak}`);
  process.exit(1);
}
