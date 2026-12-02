// three.js scene for the die tour. Boxes come from tour/data as Uint16 [x0, y0, x1, y1] (see
// tools/export_gds.py); the vertex shader scales a unit shape into each box, so the GPU holds
// the Uint16 data as it arrived.
//
// Speed: the die has 1.4 M boxes. Far views draw each box as one flat quad (2 triangles).
// Close views (a step with `detail`) add solid blocks (a 5-sided box, 10 triangles) for the
// boxes inside a small window only, built on demand, and hide the quads of those layers.
import * as THREE from "three";

const VERT = `
attribute vec4 box;            // normalised Uint16: 0..1 of 65535 steps
uniform float span;            // 65535 * q, in um
uniform float z0, t;           // bottom and thickness of this layer, in um (after zscale)
varying vec3 vN;
void main() {
  vec4 b = box * span;
  vec3 p = vec3(mix(b.x, b.z, position.x), z0 + t * position.y, -mix(b.y, b.w, position.z));
  vN = normalMatrix * normal;
  gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
}`;
const FRAG = `
uniform vec3 color;
uniform float opacity;
varying vec3 vN;
void main() {
  vec3 L = normalize(vec3(0.4, 0.8, 0.5));
  float d = abs(dot(normalize(vN), L));
  gl_FragColor = vec4(color * (0.5 + 0.6 * d), opacity);
  #include <colorspace_fragment>
}`;

export const CELL_COLORS = ["#8a94a6", "#b0567a", "#5c8fbf", "#e2ddd2", "#5a4590"];
const GHOST = "#cdc6b8";       // logic cells behind a highlighted block

function quadGeometry() {
  // the top face of the unit box, facing up
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(
    [0, 1, 0, 1, 1, 0, 1, 1, 1, 0, 1, 1], 3));
  g.setAttribute("normal", new THREE.Float32BufferAttribute(
    [0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0], 3));
  g.setIndex([0, 2, 1, 0, 3, 2]);
  return g;
}

function blockGeometry() {
  // unit box without its bottom face
  const g = new THREE.BoxGeometry(1, 1, 1).translate(0.5, 0.5, 0.5);
  const idx = g.index.array;
  const keep = [];
  for (let f = 0; f < idx.length; f += 6) if (f !== 18) keep.push(...idx.slice(f, f + 6)); // -y
  g.setIndex(keep);
  return g;
}

export class DieScene {
  constructor(canvas, meta) {
    this.meta = meta;
    this.canvas = canvas;
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: devicePixelRatio < 2,
                                              alpha: true, powerPreference: "high-performance" });
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5));
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(35, 1, 1, 20000);
    this.meshes = {};              // name -> mesh (quads, and detail_* blocks)
    this.data = {};                // name -> {u16, z0, t, color} for building detail blocks
    this.fade = {};                // name -> target opacity
    this.zscale = 3;               // um of height per layer step
    this.quad = quadGeometry();
    this.block = blockGeometry();
    const [w, h] = meta.die;
    this.view = { target: [w / 2, 0, -h / 2], dist: w * 1.3, azimuth: 0, elevation: 60 };
    this.addSubstrate();
    new ResizeObserver(() => this.resize()).observe(canvas.parentElement);
  }

  addSubstrate() {
    const [w, h] = this.meta.die;
    const s = new THREE.Mesh(new THREE.BoxGeometry(w + 20, 8, h + 20),
                             new THREE.MeshBasicMaterial({ color: 0xe9e4da }));
    s.position.set(w / 2, -4.05, -h / 2);
    this.scene.add(s);
  }

  material(z0, t, color) {
    return new THREE.ShaderMaterial({
      vertexShader: VERT, fragmentShader: FRAG, transparent: true, side: THREE.DoubleSide,
      uniforms: {
        span: { value: 65535 * this.meta.q }, z0: { value: z0 }, t: { value: t },
        color: { value: new THREE.Color(color) }, opacity: { value: 0 },
      },
    });
  }

  instanced(geo, u16, stride, mat) {
    const g = new THREE.InstancedBufferGeometry();
    g.index = geo.index;
    g.setAttribute("position", geo.getAttribute("position"));
    g.setAttribute("normal", geo.getAttribute("normal"));
    const a = new THREE.InstancedInterleavedBuffer(u16, stride, 1);
    g.setAttribute("box", new THREE.InterleavedBufferAttribute(a, 4, 0, true));
    g.instanceCount = u16.length / stride;
    const m = new THREE.Mesh(g, mat);
    m.frustumCulled = false;       // the unit shape's bounds mean nothing
    m.visible = false;
    return m;
  }

  addBoxes(name, u16, z0, t, color, order = 0) {
    this.data[name] = { u16, z0, t, color };
    const m = this.instanced(this.quad, u16, 4, this.material(z0, t, color));
    m.renderOrder = order;
    this.scene.add(m);
    this.meshes[name] = m;
    return m;
  }

  // far views: one plane per metal layer with its coverage texture (data/tex_<name>.png)
  addLayer(L, texture) {
    const [w, h] = this.meta.die;
    texture.anisotropy = this.renderer.capabilities.getMaxAnisotropy();
    texture.colorSpace = THREE.NoColorSpace;
    const mat = new THREE.ShaderMaterial({
      transparent: true, depthWrite: false, side: THREE.DoubleSide,
      uniforms: { map: { value: texture }, color: { value: new THREE.Color(L.color) },
                  opacity: { value: 0 } },
      vertexShader: `varying vec2 vUv;
        void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `uniform sampler2D map; uniform vec3 color; uniform float opacity;
        varying vec2 vUv;
        void main() {
          // coverage averages down to faint grey in mipmaps; lift it so the layer still reads
          float a = clamp(pow(texture2D(map, vUv).r, 0.6) * 1.5, 0.0, 1.0);
          gl_FragColor = vec4(color, a * opacity);
          #include <colorspace_fragment>
        }`,
    });
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h).rotateX(-Math.PI / 2), mat);
    m.position.set(w / 2, (L.z + L.t) * this.zscale, -h / 2);
    m.renderOrder = L.z + 1;
    m.visible = false;
    m.userData.noDepth = true;
    m.userData.L = L;
    this.scene.add(m);
    this.meshes[L.name] = m;
    this.layerMeta = { ...(this.layerMeta || {}), [L.name]: L };
  }

  // close views: the boxes of a layer near rect (um), from the tiles that can hold them
  // (a tile holds the boxes whose centre is in it, at most half a tile in size) and the
  // layer's "long" file; tiles are fetched once and cached
  async ensureBoxes(names, rect) {
    this.tileCache ||= {};
    for (const n of names) {
      const L = this.layerMeta?.[n];
      if (!L) continue;
      const [tw, th] = L.tile_um;
      const files = [L.file.replace("{t}", "long")];
      for (let tx = Math.max(0, Math.floor((rect[0] - tw / 2) / tw));
           tx <= Math.min(L.tiles[0] - 1, Math.floor((rect[2] + tw / 2) / tw)); tx++) {
        for (let ty = Math.max(0, Math.floor((rect[1] - th / 2) / th));
             ty <= Math.min(L.tiles[1] - 1, Math.floor((rect[3] + th / 2) / th)); ty++) {
          files.push(L.file.replace("{t}", `${tx}_${ty}`));
        }
      }
      const parts = await Promise.all(files.map(async (f) =>
        (this.tileCache[f] ||= await this.fetchBoxes(f))));
      const u16 = new Uint16Array(parts.reduce((a, p) => a + p.length, 0));
      let o = 0;
      for (const p of parts) { u16.set(p, o); o += p.length; }
      this.data[n] = { u16, z0: L.z * this.zscale, t: L.t * this.zscale, color: this.colorOf(n) };
    }
  }

  // cells by kind (fillers are not drawn: the substrate stands in for them), plus a "ghost"
  // copy of all logic cells used as the background behind highlighted blocks
  addCells(u16) {
    const s = 5, n = u16.length / s, byKind = [[], [], [], [], []];
    for (let i = 0; i < n; i++) byKind[u16[i * s + 4]].push(i);
    const pick = (idx) => {
      const out = new Uint16Array(idx.length * 4);
      idx.forEach((i, j) => out.set(u16.subarray(i * s, i * s + 4), j * 4));
      return out;
    };
    const t = 0.6 * this.zscale;
    byKind.forEach((idx, k) => {
      if (k === 3) return;
      this.addBoxes("cells_" + this.meta.cells.kinds[k], pick(idx), 0, t, CELL_COLORS[k]);
    });
    this.addBoxes("ghost", pick([...byKind[0], ...byKind[1], ...byKind[2]]), 0, t * 0.5, GHOST);
  }

  // the block map: cells recoloured by the block they belong to (tools/export_regions.py)
  addModules(cells, mod, regions) {
    const s = 5, n = cells.length / s, by = {};
    for (let i = 0; i < n; i++) if (mod[i] !== 255) (by[mod[i]] ||= []).push(i);
    for (const r of regions.modules) {
      const idx = by[r.index] || [];
      const out = new Uint16Array(idx.length * 4);
      idx.forEach((i, j) => out.set(cells.subarray(i * s, i * s + 4), j * 4));
      this.addBoxes("mod_" + r.id, out, 0.05, 0.7 * this.zscale, r.color, 1);
    }
  }

  // solid blocks for the boxes of `names` inside rect [x0, y0, x1, y1] (um)
  buildDetail(rect, names) {
    for (const k of Object.keys(this.meshes)) {
      if (!k.startsWith("detail_")) continue;
      this.scene.remove(this.meshes[k]);
      this.meshes[k].geometry.dispose();
      delete this.meshes[k];
      delete this.fade[k];
    }
    if (!rect) return;
    const q = this.meta.q;
    const r = rect.map((v) => v / q);
    for (const name of names) {
      const d = this.data[name];
      if (!d) continue;
      const u = d.u16, keep = [];
      for (let i = 0; i < u.length; i += 4) {
        if (u[i + 2] >= r[0] && u[i] <= r[2] && u[i + 3] >= r[1] && u[i + 1] <= r[3]) keep.push(i);
      }
      const out = new Uint16Array(keep.length * 4);
      keep.forEach((i, j) => out.set(u.subarray(i, i + 4), j * 4));
      const m = this.instanced(this.block, out, 4, this.material(d.z0, d.t, d.color));
      this.scene.add(m);
      this.meshes["detail_" + name] = m;
    }
  }

  // the slowest path at the slow corner (data/path.json): a tube above the metal, revealed
  // from its start to its end in a loop; uv.x of a TubeGeometry runs 0..1 along it
  addPath(path) {
    const pts = [];
    const lift = 12 * this.zscale;
    for (const s of path.stages) {
      const p = new THREE.Vector3(s.x, lift, -s.y);
      if (pts.length) {                               // route x first, then y, like a wire
        const a = pts[pts.length - 1];
        if (a.x !== p.x && a.z !== p.z) pts.push(new THREE.Vector3(p.x, lift, a.z));
      }
      pts.push(p);
    }
    const curve = new THREE.CurvePath();
    for (let i = 1; i < pts.length; i++) {
      if (pts[i].distanceTo(pts[i - 1]) > 0.01) curve.add(new THREE.LineCurve3(pts[i - 1], pts[i]));
    }
    // about 0.4 % of the die wide, so it still reads from the whole-die view
    const geo = new THREE.TubeGeometry(curve, pts.length * 8, 0.004 * this.meta.die[0], 6, false);
    const mat = new THREE.ShaderMaterial({
      transparent: true, depthTest: false,
      uniforms: { opacity: { value: 0 }, progress: { value: 0 }, color: { value: new THREE.Color("#e8412c") } },
      vertexShader: `varying float u; void main() { u = uv.x;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `uniform float opacity, progress; uniform vec3 color; varying float u;
        void main() {
          if (u > progress) discard;
          float head = smoothstep(progress - 0.06, progress, u);   // a bright head on the front
          gl_FragColor = vec4(mix(color, vec3(1.0, 0.9, 0.5), head), opacity);
          #include <colorspace_fragment>
        }`,
    });
    const m = new THREE.Mesh(geo, mat);
    m.visible = false;
    m.renderOrder = 20;
    m.userData.noDepth = true;
    this.scene.add(m);
    this.meshes.path = m;
    this.pathData = path;
  }

  // the cells step: one logic cell near the patch centre rises out of its row
  buildLift(cx, cy) {
    if (this.meshes.lift) {
      this.scene.remove(this.meshes.lift);
      delete this.meshes.lift;
      delete this.fade.lift;
    }
    if (cx === undefined) return;
    const u = this.data.cells_logic?.u16;
    if (!u) return;
    const q = this.meta.q, X = cx / q, Y = cy / q;
    let best = 0, bd = Infinity;
    for (let i = 0; i < u.length; i += 4) {
      const d = ((u[i] + u[i + 2]) / 2 - X) ** 2 + ((u[i + 1] + u[i + 3]) / 2 - Y) ** 2;
      if (d < bd) { bd = d; best = i; }
    }
    const t = 0.6 * this.zscale;
    const m = this.instanced(this.block, u.slice(best, best + 4), 4, this.material(0, t, "#f5a623"));
    m.renderOrder = 5;
    this.scene.add(m);
    this.meshes.lift = m;
  }

  // colour of a layer or cell mesh under the current scheme (palette.js)
  colorOf(name) {
    const p = this.palette || {};
    if (this.layerMeta?.[name]) return p.layers?.[name] || this.layerMeta[name].color;
    const k = this.meta.cells.kinds.indexOf(name.replace("cells_", ""));
    if (name.startsWith("cells_") && k >= 0) return p.cells?.[k] || CELL_COLORS[k];
    return null;
  }

  setPalette(p) {
    this.palette = p;
    for (const [n, m] of Object.entries(this.meshes)) {
      const base = n.startsWith("detail_") ? n.slice(7) : n;
      const c = this.colorOf(base);
      if (!c) continue;
      m.material.uniforms.color.value.set(c);
      if (this.data[base]) this.data[base].color = c;
    }
    this.render();
  }

  resize() {
    const p = this.canvas.parentElement;
    this.renderer.setSize(p.clientWidth, p.clientHeight, false);
    this.camera.aspect = p.clientWidth / p.clientHeight;
    this.camera.updateProjectionMatrix();
    this.render();
  }

  apply(v) {
    const r = v.dist, el = (v.elevation * Math.PI) / 180, az = (v.azimuth * Math.PI) / 180;
    const [x, y, z] = v.target;
    this.camera.position.set(x + r * Math.cos(el) * Math.sin(az), y + r * Math.sin(el),
                             z + r * Math.cos(el) * Math.cos(az));
    this.camera.lookAt(x, y, z);
    this.camera.near = r / 100;
    this.camera.far = r * 10;
    this.camera.updateProjectionMatrix();
  }

  // step state -> world view (steps.js gives target and dist as fractions of the die)
  toView(v) {
    const [w, h] = this.meta.die;
    // steps are written for a landscape panel; back off on a narrow one so the die still fits
    const fit = Math.max(1, 1.5 / this.camera.aspect);
    return { target: [v.target[0] * w, 0, -v.target[1] * h], dist: v.dist * w * fit,
             azimuth: v.azimuth, elevation: v.elevation };
  }

  setStep(step, regions, animate = true) {
    const [w, h] = this.meta.die;
    const show = step.show || [];
    const mods = new Set(step.modules || []);
    const named = Object.keys(this.meshes).filter((n) => show.some((p) => n.startsWith(p)));
    const solid = step.detail ? named.filter((n) => !n.startsWith("mod_")) : [];
    this.buildDetail(null);
    const token = (this.token = (this.token || 0) + 1);
    if (step.detail) {
      const [cx, cy, half] = step.detail;
      const rect = [cx * w - half, cy * h - half, cx * w + half, cy * h + half];
      this.ensureBoxes(solid, rect).then(() => {
        if (token !== this.token) return;          // the reader has scrolled on
        this.buildDetail(rect, solid);
        for (const n of Object.keys(this.meshes)) {
          if (n.startsWith("detail_")) this.fade[n] = step.opacity?.[n.slice(7)] ?? 1;
        }
        if (this.liftAt) {
          this.buildLift(...this.liftAt);
          this.fade.lift = 1;
        }
        this.kick();
      });
    }
    for (const n of Object.keys(this.meshes)) {
      let on;
      if (n.startsWith("detail_")) on = true;
      else if (n.startsWith("mod_")) on = mods.has(n.slice(4));
      else if (n === "ghost") on = mods.size > 0;
      else if (n === "path") on = !!step.path;
      else if (n === "lift") on = !!step.lift;
      else on = show.some((p) => n.startsWith(p)) && !solid.includes(n);
      this.fade[n] = on ? step.opacity?.[n] ?? 1 : 0;
    }
    this.flow = step.flow || null;
    this.explodeTo = step.explode || 1;
    const labels = regions.modules.filter((r) => mods.has(r.id));
    if (step.pins && this.pins) {
      for (const p of this.pins) labels.push({ label: p.name, centre: [p.x, p.y], cls: "pin" });
    }
    if (step.path && this.pathData) {
      const st = this.pathData.stages, a = st[0], b = st[st.length - 1];
      labels.push({ label: "start: SRAM read", centre: [a.x, a.y], color: "#e8412c" },
                  { label: `end: flip-flop, ${this.pathData.arrival.toFixed(1)} ns later`,
                    centre: [b.x, b.y], color: "#e8412c" });
    }
    this.labelFor(labels);
    this.buildLift();
    if (step.lift) this.liftAt = [step.detail[0] * w, step.detail[1] * h];
    this.spin = !!step.spin;
    this.pathOn = !!step.path;
    if (!step.lift) this.liftAt = null;
    this.animateTo(this.toView(step.view), animate ? step.ms || 1100 : 0);
  }

  labelFor(list) {
    const box = document.getElementById("labels");
    box.replaceChildren();
    this.labels = list.map((r) => {
      const d = document.createElement("div");
      d.className = "label " + (r.cls || "");
      d.textContent = r.label;
      if (r.color) d.style.borderColor = r.color;
      box.append(d);
      return { el: d, id: r.id, pin: r.cls === "pin",
               at: [r.centre[0], (r.cls === "pin" ? 0 : 3) * this.zscale, -r.centre[1]] };
    });
  }

  placeLabels() {
    const p = this.canvas.parentElement, v = new THREE.Vector3();
    const placed = [];
    for (const L of this.labels || []) {
      v.set(...L.at).project(this.camera);
      const off = v.z > 1 || Math.abs(v.x) > 1.1 || Math.abs(v.y) > 1.1;
      L.el.style.display = off ? "none" : "";
      if (off) continue;
      if (L.pin) {                                    // pin tags: no pushing, hanging down into the die
        L.el.style.transform = `translate(${((v.x + 1) / 2) * p.clientWidth}px, ${((1 - v.y) / 2) * p.clientHeight}px) rotate(90deg) translate(6px, -50%)`;
        continue;
      }
      placed.push({ L, x: ((v.x + 1) / 2) * p.clientWidth, y: ((1 - v.y) / 2) * p.clientHeight });
    }
    // push overlapping labels apart vertically (labels are about 22 px tall)
    placed.sort((a, b) => a.y - b.y);
    for (let i = 1; i < placed.length; i++) {
      for (let j = 0; j < i; j++) {
        const a = placed[j], b = placed[i];
        const wide = (a.L.el.offsetWidth + b.L.el.offsetWidth) / 2 + 6;
        if (Math.abs(a.x - b.x) < wide && b.y - a.y < 24) b.y = a.y + 24;
      }
    }
    for (const { L, x, y } of placed) {
      L.el.style.transform = `translate(${x}px, ${y}px) translate(-50%, -50%)`;
    }
  }

  // opacity of every mesh eased toward its target; true while anything is still moving
  stepFades(dt) {
    let moving = false;
    const k = Math.min(dt / 350, 1);
    const now = performance.now();
    for (const [n, m] of Object.entries(this.meshes)) {
      const u = m.material.uniforms.opacity;
      let target = this.fade[n] ?? 0;
      if (this.flow && target > 0 && n.startsWith("mod_")) {
        // part III: the blocks light up in order, one after another, looping
        const i = this.flow.indexOf(n.slice(4));
        if (i >= 0) {
          const phase = ((now / 700 - i) % this.flow.length + this.flow.length) % this.flow.length;
          target = phase < 1 ? 1 : 0.35;
          moving = true;
        }
      }
      if (n === "path" && target > 0) {
        // the signal runs the path in about 2.6 s (26 ns, slowed 10^8 times), then waits 0.8 s
        const pr = m.material.uniforms.progress;
        pr.value = Math.min(((now / 3400) % 1) * 1.3, 1);
        moving = true;
      }
      if (n === "lift") {
        const z = m.material.uniforms.z0;
        z.value += (5 * this.zscale - z.value) * Math.min(dt / 600, 1);
        if (Math.abs(z.value - 5 * this.zscale) > 0.05) moving = true;
      }
      if (m.userData.L) {
        // layer planes: "explode" stretches the stack so the layers come apart
        const L = m.userData.L, cur = m.userData.ex ?? 1;
        const ex = cur + (this.explodeTo - cur) * k;
        m.userData.ex = Math.abs(ex - this.explodeTo) < 0.01 ? this.explodeTo : ex;
        if (m.userData.ex !== this.explodeTo) moving = true;
        m.position.y = (L.z + L.t) * this.zscale * m.userData.ex;
      }
      u.value += (target - u.value) * k;
      if (Math.abs(target - u.value) < 0.01) u.value = target;
      else moving = true;
      m.visible = u.value > 0.01;
      m.material.depthWrite = !m.userData.noDepth && u.value > 0.99;
    }
    return moving;
  }

  animateTo(to, ms) {
    let dAz = to.azimuth - this.view.azimuth;
    if (Math.abs(dAz) > 180) dAz -= 360 * Math.sign(dAz);
    this.tween = { from: structuredClone(this.view), to, dAz, ms, t0: performance.now() };
    this.instant = !ms;
    cancelAnimationFrame(this.raf);
    this.raf = null;
    this.kick();
  }

  // keep the frame loop running (new detail blocks to fade in) without restarting the tween
  kick() {
    if (this.raf) return;
    const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
    const lerp = (a, b, t) => a + (b - a) * t;
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let last = performance.now();
    const tick = (now) => {
      const { from, to, ms, t0 } = this.tween;
      const t = ms ? Math.min(Math.max(now - t0, 0) / ms, 1) : 1;
      const e = ease(t);
      if (this.spin && t >= 1 && !still) this.tween.dAz += 0.06;
      this.view = {
        target: from.target.map((a, i) => lerp(a, to.target[i], e)),
        // distance on a log scale, so a 40x zoom does not rush through the middle
        dist: Math.exp(lerp(Math.log(from.dist), Math.log(to.dist), e)),
        azimuth: from.azimuth + this.tween.dAz * e,
        elevation: lerp(from.elevation, to.elevation, e),
      };
      // rAF timestamps can be slightly older than t0, so clamp
      const fading = this.stepFades(this.instant ? 1e9 : Math.max(0, now - last));
      this.instant = false;
      last = Math.max(last, now);
      this.render();
      if (t < 1 || fading || (this.spin && !still)) this.raf = requestAnimationFrame(tick);
      else this.raf = null;
    };
    this.raf = requestAnimationFrame(tick);
  }

  render() {
    this.apply(this.view);
    this.renderer.render(this.scene, this.camera);
    this.placeLabels();
  }
}
