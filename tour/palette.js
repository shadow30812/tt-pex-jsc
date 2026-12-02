// Colour schemes for the panel. "warm" uses the colours in layers.json and CELL_COLORS; the
// others override them. Cell colours are by kind: logic, flip-flop, buffer, filler, macro.
export const PALETTES = {
  warm: { label: "warm" },
  klayout: { label: "klayout",
             layers: { Metal1: "#3a6ee8", Metal2: "#d24bd2", Metal3: "#1fb3b3", Metal4: "#e3b81c" },
             cells: ["#9aa0a6", "#e05050", "#4fa04f", "#e2ddd2", "#8040c0"] },
  mono: { label: "mono",
          layers: { Metal1: "#9a9a9a", Metal2: "#7a7a7a", Metal3: "#5a5a5a", Metal4: "#3a3a3a" },
          cells: ["#b8b8b8", "#505050", "#8a8a8a", "#e2e2e2", "#202020"] },
};

export function savedPalette() {
  try { return PALETTES[localStorage.getItem("pex-tour-scheme")] ? localStorage.getItem("pex-tour-scheme") : "warm"; }
  catch { return "warm"; }
}

export function savePalette(name) {
  try { localStorage.setItem("pex-tour-scheme", name); } catch { /* private mode */ }
}
