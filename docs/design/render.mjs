// Render every .dot file in diagrams/ to images/ as SVG and as a 2400 px wide PNG.
// Uses Graphviz compiled to WebAssembly, so no system packages are needed:
//   npm install && npm run render
import { mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { Resvg } from "@resvg/resvg-js";
import { instance } from "@viz-js/viz";

const here = new URL(".", import.meta.url);
const viz = await instance();
mkdirSync(new URL("images/", here), { recursive: true });

for (const file of readdirSync(new URL("diagrams/", here)).filter((f) => f.endsWith(".dot")).sort()) {
  const name = file.slice(0, -4);
  const svg = viz.renderString(readFileSync(new URL(`diagrams/${file}`, here), "utf8"), { format: "svg" });
  writeFileSync(new URL(`images/${name}.svg`, here), svg);
  const png = new Resvg(svg, {
    fitTo: { mode: "width", value: 2400 },
    font: { loadSystemFonts: true, defaultFontFamily: "Helvetica" },
  }).render();
  writeFileSync(new URL(`images/${name}.png`, here), png.asPng());
  console.log(`rendered ${name} (${png.width} x ${png.height})`);
}
