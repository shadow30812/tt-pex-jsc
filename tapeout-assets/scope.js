// All traces are transition lists in model sample coordinates. Keep the time scale
// linear, including the quiet interval between frames.
function signalAt(edges, cycle) {
  let level = edges[0][1];
  for (const [time, value] of edges) {
    if (time > cycle) break;
    level = value;
  }
  return level;
}

function drawScope(container, {channels, start, end, guides = [], cursor, axis, description}) {
  const width = Math.max(275, Math.round(container.clientWidth || 760));
  const left = width < 480 ? 47 : 82;
  const right = width - 13;
  const lane = 53;
  const bottom = 28 + channels.length * lane;
  const x = t => left + (t - start) / (end - start) * (right - left);
  const NS = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(NS, 'svg');
  svg.setAttribute('viewBox', '0 0 '+width+' '+(bottom+31));
  svg.setAttribute('role','img');
  svg.setAttribute('aria-label',description);
  function mark(tag, attrs, label) {
    const node = document.createElementNS(NS, tag);
    Object.entries(attrs).forEach(([key, val]) => node.setAttribute(key,val));
    if (label !== undefined) node.textContent = label;
    svg.append(node);
    return node;
  }
  const divisions = width < 450 ? 4 : 8;
  for(let i=0;i<=divisions;i++){
    const t=start+(end-start)*i/divisions;
    mark('line',{x1:x(t),x2:x(t),y1:13,y2:bottom,class:'grid'});
    if(i%2===0) mark('text',{x:x(t),y:bottom+17,'text-anchor':i===0?'start':i===divisions?'end':'middle',class:'axis'},axis(t));
  }
  guides.filter(t=>t>=start && t<=end).forEach(t=>mark('line',{x1:x(t),x2:x(t),y1:10,y2:bottom,class:'guide'}));
  channels.forEach(([name,edges],index)=>{
    const top=29+index*lane, y=value=>top+(value?0:23);
    const color='var(--trace'+(index+1)+')';
    mark('text',{x:8,y:top+15,fill:color,'font-size':width<480?11:13},name);
    let path='M '+left+' '+y(signalAt(edges,start));
    for(const [t,v] of edges) if(t>start && t<=end) path+=' H '+x(t)+' V '+y(v);
    path+=' H '+right;
    mark('path',{d:path,stroke:color,fill:'none','stroke-width':2.3,'stroke-linejoin':'round'});
  });
  if(Number.isFinite(cursor) && cursor>=start && cursor<=end){
    mark('line',{x1:x(cursor),x2:x(cursor),y1:9,y2:bottom,class:'cursor'});
    mark('circle',{cx:x(cursor),cy:9,r:3.7,fill:'white'});
  }
  container.replaceChildren(svg);
}
