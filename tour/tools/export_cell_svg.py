"""One standard cell from the layout GDS, top-down, as SVG (the cell and transistor views).

  python tour/tools/export_cell_svg.py <gds> <cell> <out.svg> [--transistor]

The cell is taken from the chip's own GDS (it carries the library cells it uses). Layers are
drawn bottom up with their pin labels. --transistor dims everything except the nMOS
transistor (lowest Activ region and the poly that crosses it) and labels its gate, source
(the side whose contact reaches VSS) and drain.
"""
import sys

import gdstk

# (layer, datatype): (name, fill, opacity), bottom to top
LAYERS = [((31, 0), "NWell", "#cfe3c8", 1), ((1, 0), "Activ", "#5fae5f", 0.85),
          ((14, 0), "pSD", "#e7b9a2", 0.35), ((5, 0), "GatPoly", "#c0392b", 0.85),
          ((8, 0), "Metal1", "#3f6fb5", 0.55), ((6, 0), "Cont", "#222222", 1)]
S = 100                                     # px per um


def overlaps(a, b):
    return a[0][0] < b[1][0] and b[0][0] < a[1][0] and a[0][1] < b[1][1] and b[0][1] < a[1][1]


def main(gds, name, out, transistor=False):
    lib = gdstk.read_gds(gds)
    cell = next(c for c in lib.cells if c.name == name)
    (x0, y0), (x1, y1) = cell.bounding_box()
    pad = 0.45
    W, H = (x1 - x0 + 2 * pad) * S, (y1 - y0 + 2 * pad) * S
    X = lambda x: (x - x0 + pad) * S                              # noqa: E731
    Y = lambda y: (y1 + pad - y) * S                              # noqa: E731
    polys = {k: [p for p in cell.polygons if (p.layer, p.datatype) == k] for k, *_ in LAYERS}

    keep = set()
    marks = []
    if transistor:
        # the lowest diffusion a gate crosses (the others are substrate and well taps)
        act, gate = min(((a, g) for a in polys[(1, 0)] for g in polys[(5, 0)]
                         if overlaps(a.bounding_box(), g.bounding_box())),
                        key=lambda ag: (ag[0].bounding_box()[0][1], ag[1].bounding_box()[0][0]))
        ab = act.bounding_box()
        gb = gate.bounding_box()
        keep = {id(act), id(gate)}
        vss = next(l for l in cell.labels if l.text in ("VSS", "VGND"))
        rail = next(p for p in polys[(8, 0)] if p.contain(vss.origin))
        sides = {}
        for c in polys[(6, 0)]:
            cb = c.bounding_box()
            if not overlaps(cb, ab):
                continue
            side = "L" if cb[1][0] <= gb[0][0] else "R"
            sides.setdefault(side, []).append(c)
            keep.add(id(c))
        src = next((s for s, cs in sides.items() if any(overlaps(c.bounding_box(),
                    rail.bounding_box()) for c in cs)), "L")
        mid_y = (ab[0][1] + ab[1][1]) / 2
        # each side's diffusion ends at the active edge or at the next gate (a shared node)
        others = [g.bounding_box() for g in polys[(5, 0)] if g is not gate
                  and overlaps(g.bounding_box(), ab)]
        lo = max([b[1][0] for b in others if b[1][0] <= gb[0][0]], default=ab[0][0])
        hi = min([b[0][0] for b in others if b[0][0] >= gb[1][0]], default=ab[1][0])
        marks = [("gate", (gb[0][0] + gb[1][0]) / 2, ab[1][1] + 0.05, 0, -1),
                 ("source" if src == "L" else "drain", (lo + gb[0][0]) / 2, mid_y, -1, 0),
                 ("drain" if src == "L" else "source", (gb[1][0] + hi) / 2, mid_y, 1, 0)]

    body = []
    for (k, lname, fill, op) in LAYERS:
        for p in polys[k]:
            pts = " ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in p.points)
            o = op if not transistor or id(p) in keep else op * 0.22
            body.append(f'<polygon points="{pts}" fill="{fill}" fill-opacity="{o:.2f}" '
                        f'data-layer="{lname}"/>')
    bx = [p for p in cell.polygons if (p.layer, p.datatype) == (189, 4)]
    for p in bx:
        pts = " ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in p.points)
        body.append(f'<polygon points="{pts}" fill="none" stroke="#888" stroke-dasharray="6 4"/>')
    if not transistor:
        for lb in cell.labels:
            if lb.layer != 8:
                continue
            x, y = X(lb.origin[0]), Y(lb.origin[1])
            w = 14 + 11 * len(lb.text)
            body.append(f'<rect x="{x - w / 2:.1f}" y="{y - 13:.1f}" width="{w}" height="24" '
                        f'rx="3" class="pin"/><text x="{x:.1f}" y="{y + 5:.1f}" '
                        f'class="pintext">{lb.text}</text>')
    for text, mx, my, dx, dy in marks:
        x, y = X(mx), Y(my)
        if dy:                                   # gate: label above, arrow down
            tx, ty, ax, ay = x, y - 120, x, y - 10
        else:                                    # source / drain: label below, arrow up
            tx, ty, ax, ay = x + dx * 10, Y(my - 1.1), x, y + 14
        body.append(f'<line x1="{tx:.1f}" y1="{ty + (8 if dy else -22):.1f}" x2="{ax:.1f}" '
                    f'y2="{ay:.1f}" class="arrow" marker-end="url(#tip)"/>'
                    f'<text x="{tx:.1f}" y="{ty:.1f}" class="mark">{text}</text>')
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W:.0f} {H:.0f}" role="img" aria-label="{name}{' nMOS transistor' if transistor else ''}">
<defs><marker id="tip" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#222"/></marker>
<style>.pin{{fill:#fff;stroke:#222;stroke-width:1.5}}.pintext{{font:600 17px ui-monospace,monospace;text-anchor:middle;fill:#222}}.arrow{{stroke:#222;stroke-width:2}}.mark{{font:600 19px ui-monospace,monospace;text-anchor:middle;fill:#222}}</style></defs>
{chr(10).join(body)}
</svg>
"""
    open(out, "w").write(svg)
    print(out, f"{W:.0f}x{H:.0f}")


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    main(*a, transistor="--transistor" in sys.argv)
