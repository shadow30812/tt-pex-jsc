// Boot: load tour/data, build the scene, let the steps drive it.
import * as THREE from "three";
import { DieScene } from "./scene.js";
import { STEPS } from "./steps.js";
import { watchSteps, watchParts } from "./scroll.js";
import { showLegend } from "./legend.js";
import { drawNetlist } from "./net.js";
import { showDiagram } from "./diagram.js";
import { PALETTES, savedPalette, savePalette } from "./palette.js";

async function bin(url, T = Uint16Array) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return new T(await r.arrayBuffer());
}

function webgl() {
  try { return !!document.createElement("canvas").getContext("webgl2"); } catch { return false; }
}

async function boot() {
  const status = document.getElementById("status");
  if (!webgl()) {
    document.getElementById("panel").classList.add("nogl");
    return;
  }
  const meta = await (await fetch("data/layers.json", { cache: "no-cache" })).json();
  // the block map is optional (CI drops it when the layout no longer matches it)
  let regions = { modules: [] }, mod = null;
  try {
    regions = await (await fetch("data/regions.json", { cache: "no-cache" })).json();
    mod = await bin("data/cell_module.bin", Uint8Array);
  } catch (e) { console.warn("no block map:", e.message); }
  const scene = new DieScene(document.getElementById("die"), meta);
  window.tour = scene;                          // for debugging in the console
  const cells = await bin("data/" + meta.cells.file);
  scene.addCells(cells);
  if (mod) scene.addModules(cells, mod, regions);
  // timing path, pins and netlist come from the DEF (committed, like the block map)
  try {
    scene.addPath(await (await fetch("data/path.json", { cache: "no-cache" })).json());
    scene.pins = await (await fetch("data/pins.json", { cache: "no-cache" })).json();
  } catch (e) { console.warn("no path or pins:", e.message); }
  let netDrawn = false;
  // panel: "3d" (the die), "svg:<name>" (img/<name>.svg) or "net" (the netlist hairball)
  const panel = (kind = "3d") => {
    const img = document.getElementById("flat"), net = document.getElementById("net");
    if (kind.startsWith("svg:")) {
      const src = `img/${kind.slice(4)}.svg`;
      if (!img.src.endsWith(src)) img.src = src;
    }
    if (kind === "net" && !netDrawn) {
      netDrawn = true;
      drawNetlist(net, meta).catch((e) => console.warn("no netlist:", e.message));
    }
    img.classList.toggle("on", kind.startsWith("svg:"));
    net.classList.toggle("on", kind === "net");
    document.getElementById("panel").classList.toggle("flat", kind !== "3d");
  };
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let current = null;
  const go = (id, animate) => {
    if (!STEPS[id]) return;
    scene.setStep(STEPS[id], regions, animate && !reduce);
    current = id;
    showLegend(STEPS[id].legend, meta, scene.palette);
    showDiagram(id);
    panel(STEPS[id].panel);
  };
  window.tourGo = go;                           // console: tourGo("cells", true)
  const first = watchSteps((id) => go(id, true));
  watchParts();
  scene.fetchBoxes = async (file) => {
    status.textContent = `loading ${file}`;
    const u = await bin("data/" + file);
    status.textContent = "";
    return u;
  };
  const loader = new THREE.TextureLoader();
  await Promise.all(meta.layers.map(async (L) =>
    scene.addLayer(L, await loader.loadAsync("data/" + L.tex))));
  status.textContent = "";
  // colour scheme picker, remembered per browser
  const pick = document.querySelector("#scheme select");
  pick.innerHTML = Object.entries(PALETTES)
    .map(([k, p]) => `<option value="${k}">${p.label}</option>`).join("");
  pick.value = savedPalette();
  scene.setPalette(PALETTES[pick.value]);
  pick.addEventListener("change", () => {
    savePalette(pick.value);
    scene.setPalette(PALETTES[pick.value]);
    if (current) showLegend(STEPS[current].legend, meta, scene.palette);
  });
  go(document.querySelector(".step.active")?.dataset.step || first, false);
}

boot().catch((e) => {
  document.getElementById("status").textContent = "error: " + e.message;
  console.error(e);
});
