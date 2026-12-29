// Each step: the camera (target and dist as fractions of the die width/height), which meshes
// are visible (name prefixes, see scene.js), which blocks are highlighted (regions.json ids).
// detail: [cx, cy, half] = solid blocks for the shown layers in a window of +-half um around
// (cx, cy) (fractions of the die); flow: blocks that light up in turn; legend: which key to show;
// opacity: {mesh name: 0..1} for shown meshes that should not be fully opaque; explode: stretch
// the layer stack by this factor. ms: camera move length (default 1100); lift: raise one cell
// out of the detail patch; panel: "svg:<img name>" or "net" in place of the 3D view; pins:
// label the pins; path: the slowest timing path.
const FAR = ["cells_logic", "cells_flip", "cells_buffer", "cells_macro", "Metal2", "Metal3", "Metal4"];
const TOP = { target: [0.5, 0.5], dist: 1.25, azimuth: 0, elevation: 88 };
const MAP = ["cells_macro"];
const PATCH = [0.30, 0.55, 40];

export const STEPS = {
  intro:   { view: TOP, show: FAR },
  layers:  { view: { target: [0.5, 0.5], dist: 1.45, azimuth: -25, elevation: 14 },
             show: [...FAR, "Metal1"], legend: "layers", explode: 30 },
  cells:   { view: { target: [0.30, 0.55], dist: 0.03, azimuth: -20, elevation: 50 },
             show: ["cells_logic", "cells_flip", "cells_buffer", "Metal1"], detail: PATCH,
             legend: "cells", opacity: { Metal1: 0.3 }, ms: 2800, lift: true },
  cell:    { view: { target: [0.30, 0.55], dist: 0.03, azimuth: -20, elevation: 50 },
             panel: "svg:nand2" },
  transistor: { view: { target: [0.30, 0.55], dist: 0.03, azimuth: -20, elevation: 50 },
             panel: "svg:nand2_nmos" },
  wires:   { view: { target: [0.30, 0.55], dist: 0.05, azimuth: -35, elevation: 38 },
             show: ["cells_logic", "cells_flip", "cells_buffer", "Metal1", "Metal2", "Metal3",
                    "Metal4"], detail: PATCH, legend: "layers" },
  power:   { view: { target: [0.5, 0.5], dist: 0.9, azimuth: 10, elevation: 55 },
             show: ["cells_macro", "Metal4"] },
  netlist: { view: TOP, panel: "net" },
  engines: { view: TOP, show: MAP, modules: ["eng0", "eng1"] },
  sram:    { view: { target: [0.075, 0.07], dist: 0.2, azimuth: 15, elevation: 45 },
             show: [...FAR, "Metal1"], modules: ["sram0"], ms: 1800,
             opacity: { Metal1: 0.25, Metal2: 0.25, Metal3: 0.25, Metal4: 0.25 } },
  crc:     { view: TOP, show: MAP, modules: ["crc"] },
  codec:   { view: TOP, show: MAP, modules: ["codec"] },
  host:    { view: TOP, show: MAP, modules: ["spi", "tx0", "rx0", "tx1", "rx1", "pins"] },
  pins:    { view: { target: [0.064, 0.93], dist: 0.11, azimuth: 0, elevation: 88 },
             show: ["Metal2", "Metal3", "Metal4"], pins: true,
             opacity: { Metal2: 0.4, Metal3: 0.4, Metal4: 0.4 } },
  timing:  { view: { target: [0.28, 0.29], dist: 0.88, azimuth: 0, elevation: 62 }, show: FAR,
             path: true, opacity: Object.fromEntries(FAR.map((n) => [n, 0.3])) },
  hand:    { view: TOP, show: MAP, modules: ["spi", "tx0"], flow: ["spi", "tx0"] },
  crc15:   { view: TOP, show: MAP, modules: ["tx0", "eng0", "crc", "rx0", "spi"],
             flow: ["tx0", "eng0", "crc", "rx0", "spi"] },
  stuff:   { view: TOP, show: MAP, modules: ["spi", "tx1", "eng1", "codec", "pins"],
             flow: ["spi", "tx1", "eng1", "codec", "pins"] },
  limits:  { view: { target: [0.5, 0.5], dist: 1.15, azimuth: -30, elevation: 35 }, show: FAR,
             spin: true },
};
