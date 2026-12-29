# Die tour

The 50 MHz export uses [run 52041031270](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52041031270).
Its DEF contains 108,374 components and 29,854 nets. Check path.json for
36 stages, arrival 20.155994 ns and slack +0.618767 ns. Keep all geometry,
the DEF and the extracted report from the same run.

The labels use the rising clock edge at the chip input as time zero.
The launch edge reaches the SRAM at 1.241942 ns. The data takes
18.914052 ns from there to the capture input. The next edge reaches
the capture clock pin at 21.200424 ns. Subtract 0.250000 ns of uncertainty
and 0.175663 ns of setup time to obtain the 20.774761 ns deadline.
The animation shows the route at a fixed playback speed.

A scrolling essay with a 3D view of the PEX layout, published by the `pages` workflow at
https://shadow30812.github.io/tt-pex-jsc/tour/. Plain ES modules and three.js 0.160 from a
CDN; no build step. The static layout is shown while the 3D view loads.
[Timing](https://shadow30812.github.io/tt-pex-jsc/tour/#timing) opens the slow path directly.

| File | What it is |
|---|---|
| `index.html`, `style.css` | the essay; each `.step` has a `data-step` id |
| `steps.js` | per step: camera, shown meshes, highlighted blocks, and the extras (see its header) |
| `scene.js` | `DieScene`: layer planes, cells, blocks, detail windows, timing path, labels, fades |
| `main.js` | loads `data/`, wires the steps, the panel overlays and the scheme picker |
| `scroll.js` | the step in the middle of the screen is the active one |
| `net.js`, `diagram.js`, `gates.js`, `wave.js`, `legend.js`, `palette.js` | netlist hairball, block diagrams, gate symbols, CAN waveform, legend, colour schemes |
| `img/` | the NAND2 cell and its transistor, from `tools/export_cell_svg.py` |

## Data

`data/` is generated. CI makes the layout part from the latest green `gds` run; the parts that
need the DEF and the STA report (block map, timing path, pins, netlist) are made locally and
committed, and CI drops them if the layout's cell count changes.

```bash
mkdir -p build && ln -s <tt_submission dir> build/sub           # the layout from a gds run
uv run --with gdstk --with numpy --with pillow python tour/tools/export_gds.py build/sub/tt_um_shadow30812_pex.gds tour/data
uv run --with numpy --with scipy python tour/tools/export_regions.py <final .def> tour/data
uv run --with numpy --with scipy python tour/tools/export_def.py <final .def> <slow corner max.rpt> tour/data
uv run --with gdstk python tour/tools/export_cell_svg.py build/sub/tt_um_shadow30812_pex.gds sg13cmos5l_nand2_1 tour/img/nand2.svg
uv run --with gdstk python tour/tools/export_cell_svg.py build/sub/tt_um_shadow30812_pex.gds sg13cmos5l_nand2_1 tour/img/nand2_nmos.svg --transistor
python3 tour/tools/can_wave.py > tour/can_frame.json
python3 -m http.server 8767 -d tour                              # http://localhost:8767/
```

The DEF and report are in the `gds` run's `GDS_logs` artifact: `runs/wokwi/final/def/` and
`runs/wokwi/*-openroad-stapostpnr/nom_slow_1p08V_125C/max.rpt`.

## Notes

- Far views draw each metal layer as one textured plane; close steps (`detail`) fetch only
  the layer tiles around their window and build solid blocks there. Keep it that way: one
  instanced cube per box (1.4 M boxes) was unusable on an integrated GPU.
- Custom shaders must end with `#include <colorspace_fragment>`, or colours come out dark.
- The block map is traced from flip-flop net names through the netlist; the pin matrix label
  spreads too far (8,579 cells), so its outline is rough.
- In a hidden browser tab, requestAnimationFrame and IntersectionObserver do not run. To test
  there: `window.requestAnimationFrame = (f) => setTimeout(() => f(performance.now()), 16)`,
  then `tourGo("cells", true)` in the console.
