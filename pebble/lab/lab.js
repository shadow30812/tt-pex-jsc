'use strict';
const byId = id => document.getElementById(id);
const hex = (n, size=2) => '0x' + n.toString(16).toUpperCase().padStart(size, '0');
const steps = [
  ['Held-out task', 'One request, two engines',
   'An AI participant programmed PEX for an unseen protocol. E0 handles a byte exchange and one retry. E1 echoes independent pulses throughout the exchange.', 1, 0, 0, 4],
  ['Transmit', 'Send 0xAF on eight rising edges',
   'The caller writes one FIFO word. E0 raises FRAME and shifts out 10101111, most significant bit first. The peer samples TX on each rising CLK edge.', 1, 0, 5, 8, 0, 1080, 'tx'],
  ['Fault injection', 'One flipped bit breaks the check',
   'The peer returns 0x59. Its complement should be 0xA6, but the last bit makes it 0xA7. E0 rejects this reply before publishing any result.', 1, 0, 23, 27, 1500, 2950, 'rx'],
  ['Concurrency', 'E1 answers while E0 is shifting',
   'PULSE rises at tick 592. E0 raises CLK four ticks later. E1 raises ECHO at tick 597 and holds it for 16 ticks, within the required 8–32 ticks.', 1, 1, 0, 3, 560, 680, 'pulse'],
  ['Recovery', 'Retry without a host write',
   'E0 saves the request and marks the second attempt. FRAME stays low for 120 ticks before E0 sends 0xAF again. E1 answers another pulse in the gap.', 1, 0, 35, 37, 2630, 4130, 'gap'],
  ['Completion', 'A valid reply reaches the caller',
   'This time 0xA6 and 0x59 are complements. E0 pushes one word, 0x04A6. Bit 10 records the retry, bits 9–8 indicate success and the low byte holds the reply.', 1, 0, 43, 46, 4390, 6120, 'rx'],
  ['Timeout', 'Two silent frames end the request',
   'For request 0x12 the peer never asserts READY. E0 stops after eight clocks each time, retries once and reports TIMEOUT with zero data. The next request needs no reset.', 5, 0, 12, 16],
  ['Firmware variant', 'Change the reply bit order',
   'A separate engineering variant accepts each reply byte least significant bit first. The wire now carries 01100101 for 0xA6. E0 reverses the bits and returns the same word.', 1, 0, 38, 40, 4390, 6120, 'rx'],
  ['Evidence & limits', 'Eight requests in one continuous run',
   'The original entry passed all eight scripted model cases, including four final errors. The LSB variant matched all eight result words in a separate run. Neither run establishes physical timing.', 1, 0, 0, 0]
];
const colors = ['#70ceff','#70ceff','#70ceff','#ffc267','#ffc267','#56e6bc','#56e6bc'];
const names = ['FRAME','CLK','TX','READY','RX','PULSE','ECHO'];
const pins = [13,14,15,2,3,4,16];
const statuses = {ok:'OK', bad:'CHECK', silent:'TIMEOUT'};
const bits = ([t,p,i]) => [p&1,p>>1&1,p>>2&1,i&1,i>>1&1,i>>2&1,p>>3&1];
const program = src => src.split('\n').map(s => s.split(';')[0].trim())
  .filter(s => s && !s.startsWith('.') && !s.endsWith(':'))
  .map((s,i) => String(i).padStart(2,'0')+'  '+s);
const cases = byId('cases'), order = byId('order'), wave = byId('wave');
let step, tour, wide;

function draw(r, lo, hi, focus) {
  const points = r.changes.map(row => [row[0], bits(row)]);
  const x = t => 111 + (t-lo)*801/(hi-lo);
  const y = i => 77+i*44;
  const at = t => points.findLast(([tick]) => tick<=t)[1];
  const edges = (i,val) => points.filter((p,k) => k && p[1][i]===val && points[k-1][1][i]!==val).map(p=>p[0]);
  let svg='';
  function label(t, a, b, color='#b5c7df', anchor='middle') {
    svg+='<text x="'+a+'" y="'+b+'" fill="'+color+'" text-anchor="'+anchor+'">'+t+'</text>';
  }
  function band(a,b,title,color) {
    svg+='<rect x="'+x(a)+'" y="8" width="'+(x(b)-x(a))+'" height="330" rx="4" fill="'+color+'" opacity=".07"/>';
    label(title,x((a+b)/2),30,color);
  }
  for(let j=0;j<=6;j++) {
    const t=Math.round(lo+j*(hi-lo)/6);
    svg+='<path d="M'+x(t)+' 42V345" stroke="#2a405b" stroke-dasharray="4 4"/>';
    label(t,x(t),365);
  }
  label('TICK',17,365,undefined,'start');
  if(focus==='tx'||focus==='rx'){
    const count=focus==='tx'?8:16;
    const rises=edges(1,1).filter(t=>t>=lo&&t<=hi);
    rises.slice(-count).forEach((t,i)=>{
      const lane=count===8?2:4;
      const color=focus==='rx'&&i===15&&lo===1500?'#ff916d':colors[lane];
      label(at(t)[lane],x(t),30,color);
      svg+='<circle cx="'+x(t)+'" cy="'+(y(lane)-at(t)[lane]*21)+'" r="4.5" fill="'+color+'"/>';
    });
  } else if(focus==='pulse') {
    band(592,597,'',colors[5]); band(597,613,'',colors[5]);
    label('5 ticks to ECHO',x(586),30,colors[5]);
    label('16 ticks high',x(607),30,colors[6]);
  } else if(focus==='gap'){
    band(2912,3032,'',colors[3]); label('120 ticks',x(2972),30,colors[3]);
    label('Send 0xAF again',x(3590),30,colors[0]);
  } else {
    edges(0,1).forEach((t,i)=>{
      const kind=r.attempts[i][0];
      band(t,edges(0,0)[i],(i?'Retry':'First attempt')+'  /  '+statuses[kind],kind==='ok'?colors[5]:'#ffa278');
    });
  }
  names.forEach((name,i)=>{
    const color=colors[i];
    label(name,16,y(i)-5,color,'start');
    label('G'+pins[i],99,y(i)-5,'#96aeca','end');
    let path='M111 '+(y(i)-21*at(lo)[i]);
    for(const [tick,b] of points) if(tick>lo && tick<=hi) path+=' H'+x(tick)+' V'+(y(i)-21*b[i]);
    svg+='<path d="'+path+' H912" stroke="'+color+'" fill="none" stroke-width="2.2"/>';
  });
  wave.setAttribute('viewBox','0 0 945 380');
  wave.innerHTML=svg+'<path id="cursor" stroke="white" opacity=".6"/>';
  const read=byId('read');
  wave.onpointerleave=()=>{byId('cursor').removeAttribute('d');read.textContent=(r.completion-16)+' ticks to result'};
  wave.onpointerleave();
  wave.onpointermove=e=>{
    const pos=(e.clientX-wave.getBoundingClientRect().left)*945/wave.clientWidth;
    const t=Math.round(lo+(pos-111)*(hi-lo)/801);
    if(t<lo||t>hi) return wave.onpointerleave();
    byId('cursor').setAttribute('d','M'+x(t)+' 39V337');
    read.textContent='t '+t+' · '+at(t).join('');
  };
}

function render(){
  const [chapter,title,story,idx,engine,a,b,lo,hi,focus]=steps[step];
  const profile=profiles[order.selectedIndex];
  const r=profile.records[cases.selectedIndex];
  const code=profile.src.map(program);
  const zoom=tour && !!focus;
  byId('chapter').textContent=tour?'0'+(step+1)+' / 09   ·   '+chapter.toUpperCase():'TRACE EXPLORER';
  byId('title').textContent=tour?title:'Request '+hex(r.q)+' · '+statuses[r.attempts.at(-1)[0]];
  byId('story').textContent=tour?story:'These are recorded test cases. The peer supplies READY and RX. PULSE comes from a separate source. The caller writes at tick 16 and reads one result after completion.';
  [...byId('steps').children].forEach((btn,i)=>{
    btn.removeAttribute('aria-current');
    if(tour&&i===step) btn.setAttribute('aria-current','step');
  });
  byId('zoom').textContent=zoom?(wide?'Zoom to step':'Full trace'):(tour?'Explore':'Resume tour');
  const last=r.attempts.at(-1)[0];
  byId('decode').innerHTML=r.attempts.map(([kind,data],i)=>{
    const check=(255-data)^(kind==='bad'?1:0);
    return '<div class="row"><span>'+(i?'02':'01')+' &nbsp;'+(kind==='silent'?'No READY':hex(data)+' / '+hex(check))+'</span><b class="'+(kind==='ok'?'ok':'bad')+'">'+statuses[kind]+'</b></div>';
  }).join('')+'<div class="result"><span>RX FIFO</span><b>'+hex(r.word,4)+'</b></div>';
  byId('mapping').textContent='E'+engine+' · '+code[engine].length+'/64 words';
  byId('code').textContent=code[engine].slice(a,b+1).join('\n');
  if(!tour || step===8){
    byId('mapping').textContent='Results · '+(order.selectedIndex?'LSB':'MSB')+' first';
    byId('code').textContent=profile.records.map(v=>hex(v.q)+' → '+hex(v.word,4)).reduce((s,line,i)=>s+(i%2?'   ':i?'\n':'')+line,'');
  }
  byId('full').replaceChildren(...code.map((lines,i)=>{
    const pre=document.createElement('pre');
    pre.textContent='E'+i+' · '+lines.length+'/64 words\n\n'+lines.join('\n');
    return pre;
  }));
  if(zoom&&!wide)draw(r,lo,hi,focus);
  else draw(r,0,r.changes.at(-1)[0]);
}
function load(){
  const n=Number(location.hash.slice(1));
  step=Number.isInteger(n)&&n>=1&&n<=9?n-1:0;
  cases.selectedIndex=steps[step][3];
  order.selectedIndex=Number(step===7);
  tour=true;wide=false;render();
}
function go(i){
  const hash='#'+((i+steps.length)%steps.length+1);
  if(location.hash===hash)load();else location.hash=hash;
}
profiles[0].records.forEach(r=>cases.add(new Option(hex(r.q)+' · '+r.attempts.map(([k])=>statuses[k]).join(' → '))));
steps.forEach(([name],i)=>{
  const btn=document.createElement('button');
  btn.title=(i+1)+' · '+name; btn.setAttribute('aria-label',btn.title);
  btn.onclick=()=>go(i);
  byId('steps').append(btn);
});
byId('prev').onclick=()=>go(step-1);
byId('next').onclick=()=>go(step+1);
cases.onchange=order.onchange=()=>{tour=false;render()};
byId('zoom').onclick=()=>{
  if(!tour)load();
  else{if(steps[step][9])wide=!wide;else tour=false;render()}
};
const dialog=document.querySelector('dialog');
byId('open').onclick=()=>dialog.showModal();
byId('close').onclick=()=>dialog.close();
window.addEventListener('keydown',e=>{
  if(dialog.open||e.target.tagName==='SELECT'||e.altKey||e.ctrlKey||e.metaKey)return;
  if(e.key==='ArrowRight')go(step+1);
  if(e.key==='ArrowLeft')go(step-1);
});
window.onhashchange=load;
load();
