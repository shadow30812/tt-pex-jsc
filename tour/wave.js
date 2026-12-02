// SVG of the CAN frame in can_frame.json: bus level over time, stuff bits marked.
export async function drawWave(el) {
  const f = await (await fetch("can_frame.json")).json();
  const n = f.bits.length, W = 8, H = 26, top = 18, w = n * W + 2;
  const stuff = new Set(f.stuff);
  let d = `M1 ${top + (f.bits[0] ? 0 : H)}`;
  f.bits.forEach((b, i) => {
    const y = top + (b ? 0 : H);
    d += ` L${1 + i * W} ${y} L${1 + (i + 1) * W} ${y}`;
  });
  const marks = f.stuff.map((i) =>
    `<rect x="${1 + i * W}" y="${top - 4}" width="${W}" height="${H + 8}" class="stuffbit"/>`).join("");
  const ticks = f.fields.map(([name, a, b], k) => {
    const x = 1 + a * W, x2 = 1 + (b + 1) * W;
    const y = top + H + 14 + (k % 2) * 12;
    return `<line x1="${x}" x2="${x}" y1="${top - 6}" y2="${y - 9}" class="tick"/>` +
           `<text x="${(x + x2) / 2}" y="${y}" class="fname">${name}</text>`;
  }).join("");
  el.innerHTML = `<svg viewBox="0 0 ${w} ${top + H + 40}" role="img"
    aria-label="CAN frame ${f.ident.toString(16)} with data ${f.data}, ${f.stuff.length} stuff bits marked">
    <text x="1" y="10" class="fname" text-anchor="start">recessive (1)</text>
    ${marks}<path d="${d}" class="trace"/>${ticks}</svg>
    <p class="caption">Identifier 0x${f.ident.toString(16)}, data "${f.data}": ${n} bus bits.
    The ${f.stuff.length} shaded bits are stuff bits: after five equal bits the sender adds
    one of the opposite level. Drawn from the reference model the firmware is tested against.</p>`;
  void stuff;
}
