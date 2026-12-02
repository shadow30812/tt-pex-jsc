// The netlist hairball: every placed cell's net drawn as straight lines from its driver to its
// loads (a sample, see tools/export_def.py), on a 2D canvas over the panel.
export async function drawNetlist(canvas, meta) {
  const [segs, info, pins] = await Promise.all([
    fetch("data/netlist.bin").then((r) => r.arrayBuffer()).then((b) => new Uint16Array(b)),
    fetch("data/netlist.json").then((r) => r.json()),
    fetch("data/pins.json").then((r) => r.json()),
  ]);
  const draw = () => {
    const p = canvas.parentElement, dpr = Math.min(devicePixelRatio, 2);
    canvas.width = p.clientWidth * dpr;
    canvas.height = p.clientHeight * dpr;
    const g = canvas.getContext("2d");
    g.scale(dpr, dpr);
    const [w, h] = meta.die, pad = 24;
    const k = Math.min((p.clientWidth - 2 * pad) / w, (p.clientHeight - 2 * pad - 60) / h);
    const ox = (p.clientWidth - w * k) / 2, oy = (p.clientHeight + h * k) / 2;
    const X = (u) => ox + u * meta.q * k, Y = (u) => oy - u * meta.q * k;
    const ink = getComputedStyle(document.body).color;
    g.strokeStyle = ink;
    g.globalAlpha = 0.5;
    g.strokeRect(ox, oy - h * k, w * k, h * k);
    const lines = new Path2D(), dots = new Path2D();
    for (let i = 0; i < segs.length; i += 4) {
      lines.moveTo(X(segs[i]), Y(segs[i + 1]));
      lines.lineTo(X(segs[i + 2]), Y(segs[i + 3]));
      dots.rect(X(segs[i]) - 1, Y(segs[i + 1]) - 1, 2, 2);
    }
    g.globalAlpha = 0.18;
    g.lineWidth = 0.6;
    g.stroke(lines);
    g.globalAlpha = 0.8;
    g.fillStyle = "#b0567a";
    g.fill(dots);
    g.globalAlpha = 1;
    g.lineWidth = 1;
    g.font = "10px ui-monospace, monospace";
    g.fillStyle = ink;
    for (const pin of pins) {
      const x = ox + pin.x * k, y = oy - pin.y * k;
      g.beginPath();
      g.arc(x, y, 2.5, 0, 7);
      g.stroke();
    }
    // the pins are too close together to name one by one at this scale
    const right = Math.max(...pins.map((q) => q.x));
    g.fillText(`${pins.length} pins`, ox + right * k + 8, oy - h * k + 4);
    g.fillStyle = getComputedStyle(document.body).getPropertyValue("--dim");
    g.font = "12px system-ui, sans-serif";
    g.fillText(`${info.drawn.toLocaleString()} of ${info.nets.toLocaleString()} nets drawn, ` +
               `${info.cells.toLocaleString()} cells`, pad, p.clientHeight - pad);
  };
  draw();
  new ResizeObserver(draw).observe(canvas.parentElement);
}
