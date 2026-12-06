// Builds the island: node build.mjs (or npm run build).
//  - venato/ui/components/island_component.js   the Venato component (one file, three.js included, works offline)
//  - dist/sky-island-demo.html                   a standalone demo page (one file, open it in any browser)
import { build } from "esbuild";
import { writeFileSync, mkdirSync } from "node:fs";

const common = { bundle: true, minify: true, legalComments: "eof", target: "es2020", logLevel: "info" };
await build({ ...common, entryPoints: ["src/component.js"], format: "esm", outfile: "../../venato/ui/components/island_component.js" });
const demo = await build({ ...common, entryPoints: ["src/standalone.js"], format: "iife", write: false });
mkdirSync("dist", { recursive: true });
const js = demo.outputFiles[0].text.replace(/<\/script/gi, "<\\/script");
writeFileSync("dist/sky-island-demo.html", `<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sky Island · Venato prototype</title></head><body><script>${js}</script></body></html>
`);
console.log("built dist/sky-island-demo.html");
