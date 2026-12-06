/* An orthographic die viewer. XY follows the hardened macro; heights and colors are illustrative.
 * The four alpha textures are downsampled GDS coverage from pex/tour/data/tex_Metal{1..4}.png.
 * They are ordinary image resources so this also works when index.html is opened from disk. */
(() => {
  'use strict';
  const host = document.getElementById('die-scene');
  if (!host) return;
  const script = document.currentScript.src;
  const asset = path => new URL(path, script).href;
  const canvas = host instanceof HTMLCanvasElement ? host : document.createElement('canvas');
  if (host !== canvas) host.append(canvas);
  canvas.style.cssText += ';display:block;width:100%;height:100%;touch-action:pan-y;cursor:grab;';
  canvas.setAttribute('role', 'img');
  canvas.setAttribute('aria-label', 'Orbitable view of four PEX metal routing layers above the silicon substrate. Layer spacing is exaggerated.');
  const context = canvas.getContext('2d');
  const layoutPath = asset('assets/substrate.webp');
  if (!context) {
    document.querySelector('.view-mode').hidden=true;
    canvas.style.background = 'url("' + layoutPath + '") center / contain no-repeat';
    window.freezeDie = { setStage() {}, reset() {}, rotate() {} };
    return;
  }
  const dieWidth = 1724.16;
  const dieDepth = 710.64;
  const corners = [[-dieWidth/2,-dieDepth/2],[dieWidth/2,-dieDepth/2],
                   [dieWidth/2,dieDepth/2],[-dieWidth/2,dieDepth/2]];
  // Camera bearing, elevation, and illustrative inter-layer spacing.
  const cameras = [[26,32,88],[34,41,58],[-25,42,73],[20,53,16]];
  const tint = ['#6db6e5','#efb777','#69d7df','#a9eff7'];
  // SRAM bounding boxes from pex/tour/data/regions.json, in GDS micrometers.
  const programs = [[3.4,3.8,240.1,68.4],[1442.1,3.8,1678.9,68.4]];
  let stage = 0;
  let [yaw,pitch,gap] = cameras[0];
  let target = [...cameras[0]];
  let frame = 0;
  let lastFrame = 0;
  let drag = null;
  let width = 0;
  let height = 0;
  let scale = 1;
  let panX = 0;
  let panY = 0;
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  function requestDraw() {
    if (!frame) frame = requestAnimationFrame(draw);
  }
  function load(path) {
    const img = new Image();
    img.onload = requestDraw;
    img.src = path;
    return img;
  }
  const maps = Array.from({length:4}, (_,i) => load(asset('assets/metal-' + (i+1) + '.png')));
  const baseMap = load(layoutPath);
  function ready(image) { return image.complete && image.naturalWidth > 0; }

  // Screen basis for camera orbit, with vertical Z kept upright.
  function basis() {
    const rad = Math.PI / 180;
    const c = Math.cos(yaw*rad), s = Math.sin(yaw*rad);
    const elevation = Math.sin(pitch*rad), up = Math.cos(pitch*rad);
    return (x,y,z) => [panX + (c*x+s*y)*scale,
                         panY + (-s*elevation*x+c*elevation*y-up*z)*scale];
  }
  function path(points, closed=false) {
    context.beginPath();
    points.forEach(([x,y],i) => i ? context.lineTo(x,y) : context.moveTo(x,y));
    if (closed) context.closePath();
  }
  function line(points,color,weight=1) {
    path(points);
    context.strokeStyle=color;
    context.lineWidth=weight;
    context.stroke();
  }
  function poly(points,color) {
    path(points,true);
    context.fillStyle=color;
    context.fill();
  }
  function face(project,z) { return corners.map(([x,y]) => project(x,y,z)); }
  function imagePlane(points,img,alpha) {
    if (!ready(img)) return;
    const [a,b,,d]=points;
    context.save();
    context.globalAlpha=alpha;
    context.transform((b[0]-a[0])/img.width,(b[1]-a[1])/img.width,
                      (d[0]-a[0])/img.height,(d[1]-a[1])/img.height,a[0],a[1]);
    context.drawImage(img,0,0);
    context.restore();
  }
  function slab(project,z,thickness,ink,edge) {
    const upper=face(project,z), lower=face(project,z-thickness);
    corners.forEach((_,i) => {
      const j=(i+1)%4;
      // A face whose edge runs leftward is on the camera-facing side.
      if (upper[j][0]>=upper[i][0]) return;
      poly([upper[i],upper[j],lower[j],lower[i]],ink);
      line([lower[i],lower[j]],edge,0.7);
    });
    return upper;
  }
  function text(value,x,y,color,align='left') {
    context.font='12px ui-monospace, monospace';
    context.textBaseline='middle';
    context.textAlign=align;
    context.fillStyle=color;
    context.fillText(value,x,y);
  }
  function drawFloor(project) {
    // Fine ground grid stays registered to the rotating substrate.
    const z=-66;
    context.save();
    const fade=context.createRadialGradient(width*.5,height*.62,0,width*.5,height*.62,width*.65);
    fade.addColorStop(0,'rgba(92,154,180,.22)');
    fade.addColorStop(.72,'rgba(79,141,175,.10)');
    fade.addColorStop(1,'rgba(79,141,175,0)');
    for (let i=-16; i<=16; i++) {
      line([project(i*160,-2200,z),project(i*160,2200,z)],fade,0.65);
      line([project(-2600,i*160,z),project(2600,i*160,z)],fade,0.65);
    }
    context.restore();
  }
  function showMemory(project,z,index) {
    const [x0,y0,x1,y1]=programs[index];
    const points=[[x0,y0],[x1,y0],[x1,y1],[x0,y1]].map(([x,y])=>
      project(x-dieWidth/2,dieDepth/2-y,z));
    poly(points,'rgba(255,189,104,.32)');
    line([...points,points[0]],'#ffe0ab',1.6);
    const center=project((x0+x1-dieWidth)/2,(dieDepth-y0-y1)/2,z);
    const dir=center[0]>width/2 ? -1 : 1;
    const labelX=Math.max(46,Math.min(width-46,center[0]+dir*52));
    const labelY=Math.max(18,Math.min(height-16,center[1]-47));
    line([center,[center[0],labelY],[labelX,labelY]],'#f6ca94',1);
    // The callout is deliberately short enough to remain legible on phone screens.
    const caption=labelX+dir*4;
    const align=dir>0?'left':'right';
    context.save();
    context.fillStyle='#0d1a2a';
    context.fillRect(align==='left'?caption-3:caption-60,labelY-10,63,20);
    text('SRAM '+index,caption,labelY,'#ffe2b3',align);
    context.restore();
  }
  // Detail coordinates use the same camera as the full die. A different XY scale
  // magnifies the 24 × 16 µm mask window; the larger Z separation exposes each layer.
  const patchWidth = 1248, patchDepth = 832;
  const palette = [
    ['#5bbae1','#234657','#adf2ff'],
    ['#73cbb4','#285957','#c0ffe8'],
    ['#d28d61','#643d32','#ffd9a7'],
    ['#ebbf88','#815435','#fff1bf']
  ];
  function patchPoint(x, y) {
    return [x * .52 - patchWidth / 2, y * .52 - patchDepth / 2];
  }
  const strips = routingDetail.map(layer => layer.map(([x0,y0,x1,y1]) => {
    const [a,b] = patchPoint(x0,y0), [c,d] = patchPoint(x1,y1);
    return {cx:(a+c)/2,cy:(b+d)/2,xy:[[a,b],[c,b],[c,d],[a,d]]};
  }));
  const patchCorners=[[-624,-416],[624,-416],[624,416],[-624,416]];
  let detailed=true;
  function finishFace(points, colors) {
    const xs=points.map(p=>p[0]),ys=points.map(p=>p[1]);
    const grad=context.createLinearGradient(Math.min(...xs),Math.min(...ys),Math.max(...xs)+1,Math.max(...ys)+1);
    colors.forEach(([at,color])=>grad.addColorStop(at,color));
    poly(points,grad);
  }
  function block(project, xy, z, thickness, sides) {
    const top=xy.map(([x,y])=>project(x,y,z));
    for(let i=0;i<4;i++){
      const j=(i+1)%4;
      if(top[j][0]>=top[i][0])continue;
      const lowJ=project(...xy[j],z-thickness),lowI=project(...xy[i],z-thickness);
      poly([top[i],top[j],lowJ,lowI],sides[i%2]);
    }
    return top;
  }
  function floorShadow(project, xy) {
    context.save();
    context.filter='blur(7px)';
    poly(xy.map(([x,y])=>project(x+40,y+48,-65)),'rgba(0,4,10,.74)');
    context.restore();
  }
  function detailScene(project) {
    floorShadow(project,patchCorners);
    const base=block(project,patchCorners,0,48,['#2c4758','#142b39']);
    finishFace(base,[[0,'#325361'],[.45,'#1e3948'],[1,'#0a1a26']]);
    line([...base,base[0]],'#799296',1);
    const angle=yaw*Math.PI/180, dz=Math.max(66,gap*1.18);
    const anchors=[];
    for(let layer=0;layer<strips.length;layer++){
      const z=24+(layer+1)*dz;
      const plane=patchCorners.map(([x,y])=>project(x,y,z));
      line([...plane,plane[0]],'rgba(176,211,222,.16)',.8);
      const [main,side,bright]=palette[layer];
      const sorted=strips[layer].map(rect=>({rect,depth:-Math.sin(angle)*rect.cx+Math.cos(angle)*rect.cy})).sort((a,b)=>a.depth-b.depth);
      // One broad highlight per layer falls across the real routes as the camera turns.
      const light=context.createLinearGradient(width*.16,0,width*.88,height*.72);
      light.addColorStop(0,main);light.addColorStop(.37,bright);light.addColorStop(.65,main);light.addColorStop(1,side);
      let anchor;
      for(const {rect} of sorted){
        const top=block(project,rect.xy,z,10+layer*2,[side,main]);
        poly(top,light);
        if(layer>1)line([top[0],top[1],top[2]],bright,.48);
        const p=top.reduce((a,b)=>a[0]>b[0]?a:b);
        if(!anchor||p[0]>anchor[0])anchor=p;
      }
      anchors.push(anchor);
    }
    const lx=width-30;
    anchors.forEach(([x,y],i)=>{
      const ly=Math.max(18,Math.min(height-10,anchors[3][1]+(3-i)*Math.max(16,(anchors[0][1]-anchors[3][1])/3)));
      line([[x,y],[lx-8,ly],[lx-4,ly]],palette[i][0],.85);
      text('M'+(i+1),lx,ly,palette[i][2]);
    });
  }
  function selectView(detail){
    detailed=detail;
    document.getElementById('detail-view').setAttribute('aria-pressed',String(detail));
    document.getElementById('die-view').setAttribute('aria-pressed',String(!detail));
    document.getElementById('view-caption').textContent=detail?'24 × 16 µm / near engine 1 SRAM':captionsByStage[stage];
    canvas.setAttribute('aria-label',detail?'Orbitable 3D close-up of 484 metal rectangles in the four routed layers near engine 1 SRAM.':'Orbitable PEX die with four routing layers and an outline marking the detail window.');
    reset();
  }
  const captionsByStage=['Four routed metal layers','TX program memory / engine 0','RX program memory / engine 1','Assembled routing stack'];
  document.getElementById('detail-view').onclick=()=>selectView(true);
  document.getElementById('die-view').onclick=()=>selectView(false);

  function paint() {
    const rect=canvas.getBoundingClientRect();
    width=rect.width; height=rect.height;
    if (!(width && height)) return;
    const dpr=Math.min(devicePixelRatio||1,2);
    const w=Math.round(width*dpr), h=Math.round(height*dpr);
    if (canvas.width!==w || canvas.height!==h) { canvas.width=w; canvas.height=h; }
    context.setTransform(dpr,0,0,dpr,0,0);
    context.clearRect(0,0,width,height);
    const bloom=context.createRadialGradient(width*.54,height*.49,0,width*.54,height*.49,width*.60);
    bloom.addColorStop(0,'rgba(50,110,140,.27)');
    bloom.addColorStop(.70,'rgba(30,70,94,.13)');
    bloom.addColorStop(1,'rgba(18,39,59,0)');
    context.fillStyle=bloom;
    context.fillRect(0,0,width,height);

    const top=20+4*gap;
    panX=panY=0; scale=1;
    let project=basis();
    const footprint=detailed?patchCorners:corners;
    const ceiling=detailed?24+4*Math.max(66,gap*1.18):top;
    const bounds=footprint.flatMap(([x,y])=>[project(x,y,ceiling),project(x,y,-52)]);
    const minX=Math.min(...bounds.map(p=>p[0])), maxX=Math.max(...bounds.map(p=>p[0]));
    const minY=Math.min(...bounds.map(p=>p[1])), maxY=Math.max(...bounds.map(p=>p[1]));
    const sidePad=Math.min(54,Math.max(40,width*.082)), verticalPad=Math.min(42,height*.10);
    scale=Math.min((width-2*sidePad)/(maxX-minX),(height-2*verticalPad)/(maxY-minY));
    panX=width*.5-scale*(minX+maxX)/2;
    panY=height*.49-scale*(minY+maxY)/2;
    project=basis();
    drawFloor(project);
    if(detailed){detailScene(project);return;}
    floorShadow(project,corners);
    const substrate=slab(project,0,42,'#192d40','#4d7891');
    finishFace(substrate,[[0,'#54798b'],[.4,'#192f41'],[1,'#385367']]);
    imagePlane(substrate,baseMap,0.6);
    line([...substrate,substrate[0]],'#6c8895',1);
    context.save();
    context.setLineDash([2,5]);
    corners.forEach(([x,y]) => line([project(x,y,0),project(x,y,top)],'rgba(143,215,230,.30)',.8));
    context.restore();
    const labelPoints=[];
    for (let i=0;i<4;i++) {
      const z=20+(i+1)*gap;
      const layer=slab(project,z,5,'rgba(12,43,63,.80)',tint[i]+'7f');
      poly(layer,i===3?'rgba(8,32,49,.42)':'rgba(6,28,45,.47)');
      imagePlane(layer,maps[i],i===3?.96:.90);
      finishFace(layer,[[0,'rgba(255,218,156,.13)'],[.42,'rgba(209,243,255,.02)'],[1,'rgba(0,13,30,.23)']]);
      line([...layer,layer[0]],tint[i],i===3?1.15:.85);
      const right=layer.reduce((p,q)=>p[0]>q[0]?p:q);
      labelPoints.push(right);
    }
    if ((stage===0 || stage===3) && width>290 && gap*scale>.8) {
      // Keep the callouts separated even when the last view closes the stack.
      for (let i=3;i>=0;i--) {
        const [x,y]=labelPoints[i];
        const yLabel=labelPoints[3][1]+(3-i)*Math.max(15,(labelPoints[0][1]-labelPoints[3][1])/3);
        line([[x,y],[x+5,y],[x+11,yLabel],[x+15,yLabel]],tint[i]+'a0',.8);
        text('M'+(i+1),x+18,yLabel,tint[i]);
      }
    }
    if(stage===0||stage===3){
      const marker=project(1460-dieWidth/2,dieDepth/2-82,top+2);
      context.beginPath();context.arc(...marker,5,0,Math.PI*2);
      context.strokeStyle='#ffce8e';context.lineWidth=1.5;context.stroke();
      line([[marker[0]-8,marker[1]],[marker[0]+8,marker[1]]],'#ffce8e',.8);
    }
    if (stage===1 || stage===2) showMemory(project,top+3,stage-1);
  }
  function draw(time) {
    frame=0;
    const amount=reduced.matches || drag ? 1 : 1-Math.exp(-Math.min(time-lastFrame || 16,48)/120);
    lastFrame=time;
    const angularDelta=((target[0]-yaw+540)%360+360)%360-180;
    yaw+=angularDelta*amount;
    pitch+=(target[1]-pitch)*amount;
    gap+=(target[2]-gap)*amount;
    if (Math.abs(angularDelta)+Math.abs(pitch-target[1])+Math.abs(gap-target[2])<.15) {
      [yaw,pitch,gap]=target;
    } else requestDraw();
    paint();
  }
  function reset() { target=detailed?[-25,34,94]:[...cameras[stage]]; requestDraw(); }
  function rotate(delta) {
    if (!Number.isFinite(delta)) return;
    target[0]=(target[0]+delta)%360; requestDraw();
  }
  function setStage(value) {
    if (!Number.isInteger(value) || value<0 || value>=cameras.length) return;
    stage=value; selectView(value===0);
  }
  window.freezeDie={setStage,rotate,reset};
  canvas.addEventListener('pointerdown',event=>{
    if (!event.isPrimary || event.button!==0) return;
    drag={x:event.clientX,y:event.clientY,yaw,pitch};
    canvas.setPointerCapture(event.pointerId);
    canvas.style.cursor='grabbing';
  });
  canvas.addEventListener('pointermove',event=>{
    if (!drag || !event.isPrimary) return;
    target[0]=(drag.yaw+(event.clientX-drag.x)*.35)%360;
    if (event.pointerType!=='touch') target[1]=Math.max(18,Math.min(75,drag.pitch+(event.clientY-drag.y)*.16));
    requestDraw();
  });
  canvas.addEventListener('lostpointercapture',()=>{drag=null; canvas.style.cursor='grab';});
  if ('ResizeObserver' in window) new ResizeObserver(requestDraw).observe(canvas);
  else window.addEventListener('resize',requestDraw);
  requestDraw();
})();
