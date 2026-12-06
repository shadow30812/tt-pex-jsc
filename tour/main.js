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

// the yellow banner over the view: what is loading, which step of how many, for how long
const banner = document.getElementById("status");
let t0 = performance.now(), tick = null;
function say(text) {
  clearInterval(tick);
  banner.hidden = !text;
  if (!text) return;
  t0 = performance.now();
  const show = () => {
    const s = (performance.now() - t0) / 1000;
    banner.innerHTML = text + (s >= 1 ? ` <span>${s.toFixed(0)} s</span>` : "");
  };
  show();
  tick = setInterval(show, 500);
}

async function boot() {
  if (!webgl()) {
    document.getElementById("panel").classList.add("nogl");
    say("<b>No WebGL here</b>: showing a still picture of the die instead of the 3D view.");
    clearInterval(tick);
    return;
  }
  say("<b>Loading the die</b> (1/2: cells and block map, about 1 MB)");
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
  // close-up steps fetch layer tiles (about 80 kB each) the first time they are shown
  let pending = 0, done = 0;
  scene.fetchBoxes = async (file) => {
    if (!pending++) done = 0;
    say(`<b>Loading close-up wiring</b> (tile ${done + 1} of ${pending}, first view only)`);
    try {
      return await bin("data/" + file);
    } finally {
      done++;
      if (!--pending) say("");
      else say(`<b>Loading close-up wiring</b> (tile ${done + 1} of ${done + pending}, first view only)`);
    }
  };
  say("<b>Loading the die</b> (2/2: metal layers, about 2 MB)");
  const loader = new THREE.TextureLoader();
  await Promise.all(meta.layers.map(async (L) =>
    scene.addLayer(L, await loader.loadAsync("data/" + L.tex))));
  say("");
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
  document.getElementById("panel").classList.remove("preview");
}

boot().catch((e) => {
  say(`<b>Loading failed</b>: ${e.message} (reload the page to retry)`);
  clearInterval(tick);
  console.error(e);
});
