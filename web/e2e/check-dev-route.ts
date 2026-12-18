/**
 * Keeps the dev fixture route out of production. `pnpm check` runs it twice:
 *
 *   node e2e/check-dev-route.ts src    no file outside src/dev reaches a dev folder, by a
 *                                      static or dynamic import, except App.tsx's one
 *                                      registration gated by import.meta.env.DEV
 *   node e2e/check-dev-route.ts dist   the build holds no dev module: no file carries the
 *                                      dev marker or a scenario's name
 */
import { readdirSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";
import { DEV_MARKER, SCENARIOS } from "../src/dev/home-scenarios.ts";

/** The import, export or require of a module path with a `dev` segment. */
const DEV_IMPORT =
  /(?:\bfrom|\bimport|\brequire)\s*\(?\s*["'`][^"'`]*\/dev(?:\/[^"'`]*)?["'`]/g;
/** App.tsx's registration, the one way in. */
const GATED =
  /import\.meta\.env\.DEV\s*\?\s*lazyPage\(\s*\(\)\s*=>\s*import\(\s*"\.\/dev\/DevHome"\s*\)/;

function files(dir: string): string[] {
  return readdirSync(dir, { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile())
    .map((entry) => join(entry.parentPath, entry.name));
}

function leaksInSource(): string[] {
  return files("src")
    .filter(
      (path) =>
        /\.(ts|tsx)$/.test(path) &&
        !/\.test\.tsx?$/.test(path) &&
        !relative("src", path).startsWith("dev/"),
    )
    .flatMap((path) => {
      const text = readFileSync(path, "utf8");
      const found = text.match(DEV_IMPORT) ?? [];
      const allowed =
        path === join("src", "App.tsx") &&
        found.length === 1 &&
        GATED.test(text)
          ? 1
          : 0;
      return found.slice(allowed).map((hit) => `${path}: ${hit}`);
    });
}

function leaksInBuild(): string[] {
  const names = [DEV_MARKER, ...Object.keys(SCENARIOS)];
  return files("dist").flatMap((path) => {
    const text = readFileSync(path, "utf8");
    return names
      .filter((name) => text.includes(name))
      .map((name) => `${path}: ${name}`);
  });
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
