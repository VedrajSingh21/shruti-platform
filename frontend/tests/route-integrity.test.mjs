import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const source = fileURLToPath(new URL("../src", import.meta.url));
function walk(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap(e => {
    const p = join(dir, e.name);
    return e.isDirectory() ? walk(p) : [p];
  });
}
const sources = walk(source).filter(p => /\.[tj]sx?$/.test(p));
const app = join(source, "app");
const routes = new Set(walk(app).filter(p => p.endsWith("page.tsx")).map(p =>
  "/" + relative(app, p).replaceAll("\\", "/").replace(/(^|\/)page\.tsx$/, "")));

test("literal internal page navigation points to actual routes", () => {
  for (const file of sources) {
    const text = readFileSync(file, "utf8");
    for (const match of text.matchAll(/href\s*[:=]\s*["'](\/[^"']*)["']/g)) {
      const route = match[1].split(/[?#]/)[0];
      if (route.startsWith("/api/")) continue;
      assert.ok(routes.has(route), `${relative(source, file)}: ${route} does not exist`);
    }
  }
});

test("production frontend contains no retired simulated specimen surfaces", () => {
  for (const name of ["components/landing-specimen.tsx", "components/acoustic-prism-25d.tsx", "lib/mock-data.ts"]) {
    assert.equal(existsSync(join(source, name)), false, name);
  }
  for (const file of sources) {
    const text = readFileSync(file, "utf8");
    assert.doesNotMatch(text, /SAMPLE_HUMAN_ANALYSIS|SAMPLE_AI_ANALYSIS|createOscillator\(|Open example|Expressive Condition/, file);
  }
});
