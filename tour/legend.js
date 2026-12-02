// The small key in the corner of the panel: cell kinds or the metal stack, per step.
import { CELL_COLORS } from "./scene.js";

const CELLS = [["logic gate", 0], ["flip-flop", 1], ["buffer / inverter", 2], ["SRAM macro", 4]];

export function showLegend(kind, meta, palette = {}) {
  const el = document.getElementById("legend");
  let rows = [];
  if (kind === "cells") rows = CELLS.map(([t, k]) => [t, palette.cells?.[k] || CELL_COLORS[k]]);
  if (kind === "layers") {
    rows = [...meta.layers].reverse().map((L) => [L.name, palette.layers?.[L.name] || L.color]);
  }
  el.innerHTML = rows.map(([t, c]) => `<div><i style="background:${c}"></i>${t}</div>`).join("");
  el.hidden = !rows.length;
}
