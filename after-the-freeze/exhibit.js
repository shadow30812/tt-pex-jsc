'use strict';
const $=id=>document.getElementById(id);
const paths=['freeze','carrier','timing','evidence'];
const captions=['Four routed metal layers','TX program memory / engine 0','RX program memory / engine 1','Assembled routing stack'];
const nextText=['Explore the carrier','Inspect the missed bit','Review the evidence','Return to the freeze'];
let stage=0,zoom='envelope',bit=0,mode='late',duration=100;
function selected(parent,key){
  $(parent).querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.v===String(key))));
}
function carrierPlot(){
  const detail=zoom==='carrier',period=1000/38,unit=562.5;
  const gap=unit*(bit?3:1);
  // In the envelope view, also show the beginning of the following burst.
  const edges=detail ? Array.from({length:6},(_,i)=>[[i*period,1],[(i+1/3)*period,0]]).flat()
                     : [[0,1],[unit,0],[unit+gap,1],[unit*2+gap,0]];
  drawScope($('carrier-chart'),{channels:[[detail?'LED':'ENV',edges]],start:0,end:detail?period*5.9:unit*5,
    axis:t=>detail?String(Math.round(t)):(t/1000).toFixed(1),
    description:detail?'38 kilohertz carrier with one-third duty cycle.':'One burst followed by '+(bit?'three units':'one unit')+' of silence, then the next burst.'});
  $('carrier-units').textContent=detail?'Time / µs':'Time / ms';
  $('carrier-note').textContent=detail?'Inside either bit’s mark, the LED flashes once every 26.3 µs. The three-tick loop gives one-third duty.':'Each mark lasts 562.5 µs. For a '+(bit?'one, the gap lasts 1.688 ms.':'zero, the gap also lasts 562.5 µs.');
  selected('carrier-zoom',zoom);selected('bit-value',bit);
}
function receiverPlot(){
  const run=freezeTiming.runs[mode][duration],s=run.scope;
  drawScope($('rx-chart'),{channels:[['G9',s.edges]],start:0,end:s.length,guides:s.reads.map(e=>e[0]),axis:t=>String(Math.round(t)),
    description:'First 100 receiver ticks. Input sampled at ticks '+s.reads.map(([i])=>i).join(', ')+'.'});
  $('verdict').dataset.ok=run.ok;$('verdict').textContent=(run.ok?'Frame received':'Incomplete frame')+' · '+run.readCount+' of 32 data bits sampled';
  $('rx-note').textContent='First sample at tick '+run.firstSampleTicks+' after the first space begins. FIFO output '+run.words.join(' / ')+'. Frame interrupt '+(run.irq?'asserted.':'clear.')+
    (!run.ok?' The late receiver misses the next burst while waiting and falls out of step.':' Expected words are 0xFF00 and 0xBA45.');
  selected('rx-mode',mode);
}
function renderStage(){
  const key=location.hash.slice(1);stage=Math.max(0,paths.indexOf(key));
  document.querySelectorAll('[data-stage]').forEach((b,i)=>{if(i===stage)b.setAttribute('aria-current','step');else b.removeAttribute('aria-current')});
  document.querySelectorAll('[data-panel]').forEach((s,i)=>s.hidden=i!==stage);
  $('view-caption').textContent=captions[stage];window.freezeDie?.setStage(stage);
  $('prev').disabled=stage===0;$('continue').textContent=nextText[stage];
  if(stage===1)carrierPlot();if(stage===2)receiverPlot();
}
for(const board of document.querySelectorAll('.memory')){
  const used=Number(board.dataset.used);board.setAttribute('aria-hidden','true');
  for(let i=0;i<64;i++){const cell=document.createElement('i');if(i<used)cell.className='filled';board.append(cell);}
}
for(const pct of freezeTiming.durations){const option=new Option(pct+'%',pct);$('duration').add(option);}
$('duration').value=duration;$('duration').onchange=e=>{duration=Number(e.target.value);receiverPlot()};
function bindGroup(id,fn){$(id).querySelectorAll('button').forEach(b=>b.onclick=()=>fn(b.dataset.v))}
bindGroup('rx-mode',v=>{mode=v;receiverPlot()});bindGroup('carrier-zoom',v=>{zoom=v;carrierPlot()});bindGroup('bit-value',v=>{bit=Number(v);carrierPlot()});
document.querySelectorAll('[data-stage]').forEach(b=>b.onclick=()=>{location.hash=paths[Number(b.dataset.stage)]});
$('prev').onclick=()=>{location.hash=paths[stage-1]};$('continue').onclick=()=>{location.hash=paths[(stage+1)%paths.length]};
$('left').onclick=()=>window.freezeDie?.rotate(-15);$('right').onclick=()=>window.freezeDie?.rotate(15);$('reset').onclick=()=>window.freezeDie?.reset();
window.addEventListener('hashchange',renderStage);window.addEventListener('resize',()=>{if(stage===1)carrierPlot();if(stage===2)receiverPlot();});
renderStage();
