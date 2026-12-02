// Block diagrams for Part III: one block in the middle, inputs from the left and outputs to
// the right as filled circles in the other block's colour, bus widths over the arrows, the
// clock as a dashed line, and the input that is active now pulsing. Ports are written by hand
// from src/ (pex_host_spi.v, pex_engine.v, pex_crc.v, pex_codec.v).
const C = { spi: "#98c1d9", tx0: "#e07a5f", rx0: "#f2a65a", eng0: "#3d5a80", crc: "#d4a017",
            eng1: "#5b7fb0", codec: "#2a9d8f", tx1: "#e07a5f", host: "#8a8a8a", pin: "#c0577a" };

export const DIAGRAMS = {
  hand: { name: "host SPI link", color: C.spi,
          inputs: [{ name: "host", label: "MOSI", width: 1, color: C.host, active: true },
                   { name: "host", label: "CS_n", width: 1, color: C.host }],
          outputs: [{ name: "tx0", label: "TX FIFO 0", width: 16, color: C.tx0 },
                    { name: "host", label: "MISO", width: 1, color: C.host }] },
  crc15: { name: "engine 0 + CRC", color: C.crc,
           inputs: [{ name: "tx0", label: "TX FIFO 0", width: 16, color: C.tx0, active: true }],
           outputs: [{ name: "rx0", label: "RX FIFO 0", width: 16, color: C.rx0 }] },
  stuff: { name: "line codec", color: C.codec,
           inputs: [{ name: "eng1", label: "engine 1", width: 1, color: C.eng1, active: true },
                    { name: "bitp", label: "bit period", width: 16, color: C.spi }],
           outputs: [{ name: "pin", label: "TXD pin", width: 1, color: C.pin }] },
};

export function showDiagram(id) {
  const el = document.getElementById("diagram");
  const d = DIAGRAMS[id];
  el.classList.toggle("on", !!d);
  if (!d) return;
  const W = 360, H = 150, bx = 130, bw = 100, by = 28, bh = 96;
  const side = (list, out) => list.map((p, i) => {
    const y = by + (bh * (i + 1)) / (list.length + 1);
    const cx = out ? W - 34 : 34, x1 = out ? bx + bw : cx + 10, x2 = out ? cx - 10 : bx;
    return `<line x1="${x1}" y1="${y}" x2="${x2}" y2="${y}" class="bus" marker-end="url(#dh)"/>
      <text x="${(x1 + x2) / 2}" y="${y - 4}" class="w">${p.width}</text>
      ${p.active ? `<circle cx="${cx}" cy="${y}" r="9" fill="${p.color}" class="pulse"/>` : ""}
      <circle cx="${cx}" cy="${y}" r="9" fill="${p.color}"/>
      <text x="${cx}" y="${y + 21}" class="pl" fill="${p.color}">${p.label}</text>`;
  }).join("");
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="block diagram: ${d.name}">
    <defs><marker id="dh" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6"
      orient="auto"><path d="M0 0L10 5L0 10z" class="dh"/></marker></defs>
    <rect x="${bx}" y="${by}" width="${bw}" height="${bh}" rx="6" fill="${d.color}" fill-opacity=".18"
      stroke="${d.color}" stroke-width="1.5"/>
    <text x="${bx + 6}" y="${by - 6}" class="bn">${d.name}</text>
    <circle cx="${bx + bw / 2}" cy="${H - 6}" r="2.5" class="ck"/>
    <line x1="${bx + bw / 2}" y1="${H - 8}" x2="${bx + bw / 2}" y2="${by + bh}" class="clk"/>
    <text x="${bx + bw / 2 + 16}" y="${H - 3}" class="pl" fill="currentColor">clk</text>
    ${side(d.inputs, false)}${side(d.outputs, true)}</svg>`;
}
