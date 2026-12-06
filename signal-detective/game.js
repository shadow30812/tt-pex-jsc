'use strict';
const files = {
  spi: {
    protocol:'SPI', short:'The first byte', title:'A byte on the bus',
    intro:'A controller sends two bytes in SPI mode 0. Catch the first one by reading MOSI on each rising edge of SCK, most significant bit first.',
    question:'Which byte left the controller first?', options:['0x69','0x96','0x2D'], answer:1,
    misses:['That is the first byte read backwards. Give the first sample a weight of 128.','','That is the second byte. Use the first eight rising edges.'],
    hints:['Switch to Detail and follow each dotted line down to MOSI.','Group the eight levels into two groups of four. Binary 1001 is hex 9.'],
    proof:'MOSI reads 1001 0110 on the first eight rising edges. Those nibbles spell 0x96. The second transfer is 0x2D.',
    range:[0,69], guides:() => captures.spi.channels['G13 SCK'].filter(e=>e[1]).slice(0,8).map(e=>e[0]),
    pinNames:['SCK','MOSI'], marker:'Clock rises', axis:'µs'
  },
  uart: {
    protocol:'UART',short:'A serial letter', title:'A letter on the line',
    intro:'The first falling edge after idle starts an 8N1 frame. Each bit lasts 12 cycles. Read the center of each data bit, least significant bit first.',
    question:'What is the first character?',options:['! · 0x21','R · 0x52','K · 0x4B'],answer:2,
    misses:['That character arrives in the next frame. Start at the first idle-to-low transition.','Check the direction of the bit weights. The first data bit is worth one.',''],
    hints:['Skip the low start bit. The first data sample is at cycle 23.','Samples 1, 2, 4 and 7 are high. Their weights are 1, 2, 8 and 64.'],
    proof:'The wire reads 11010010 in time order. With the first bit worth one, the value is 75, or 0x4B, the ASCII letter K.',
    range:[0,126],guides:()=>Array.from({length:8},(_,i)=>23+12*i),pinNames:['TX'],marker:'Data centers',axis:'µs'
  },
  i2c: {
    protocol:'I²C',short:'Address & ACK', title:'Who answered?',
    intro:'After START, the controller puts seven address bits and one direction bit on SDA. The target can pull SDA low on the ninth clock to acknowledge.',
    question:'Which transaction does the first byte describe?',options:['Write to 0x50 · ACK','Read from 0x50 · ACK','Write to 0xA0 · NACK'],answer:0,
    misses:['','The eighth bit is low. That selects a write.','The eighth bit is the direction. On the ninth clock, SDA is low.'],
    hints:['Follow SDA when SCL rises. Read the first seven bits as one address.','On the wire, the first eight bits form 0xA0. Shift it right once to recover the address.'],
    proof:'The first seven rising edges give 1010000, or 0x50. The eighth reads 0 for write. On clock nine SDA stays low, so the target acknowledged.',
    range:[0,140],guides:()=>captures.i2c.channels['G1 SCL'].filter(([i,v])=>i>0&&v).slice(0,9).map(e=>e[0]),pinNames:['SDA','SCL'],marker:'Clock rises',axis:'µs'
  },
  led: {
    protocol:'WS2812',short:'A pixel in pulses',title:'What color is the pixel?',
    intro:'A pixel takes 24 bits in green, red, blue order. A long high pulse is a one and a short high pulse is a zero. The first pulse of each byte carries its highest bit.',
    question:'Which RGB color did the chip send?',options:['#8000FF','#0080FF','#00FF80'],answer:1,
    misses:['That keeps the wire’s green byte in the red position.','','Check the middle group. All eight pulses there are short.'],
    hints:['Full capture shows all 24 pulses. Detail isolates the green byte.','Compare the groups. The first has one long pulse, the second has none and the third has eight.'],
    proof:'The three wire bytes are G=80, R=00, B=FF. Written in ordinary RGB order, the pixel is #0080FF.',
    range:[0,385],guides:()=>captures.led.channels['G14 DATA'].filter(e=>e[1]).filter((_,i)=>i%8===0).map(e=>e[0]),pinNames:['DATA'],marker:'Byte starts',axis:'µs',fullFirst:true
  },
  ir: {
    protocol:'NEC infrared',short:'The held button',title:'Did someone press twice?',
    intro:'The plot shows the LED’s demodulated carrier envelope. A full command carries 32 data bits after its leader. A held-key repeat has a shorter space and one closing burst.',
    question:'What does the second transmission mean?',options:['A different key','The same full command again','The key is still held'],answer:2,
    misses:['A new command would need 32 data bits after its leader.','Compare the two packet lengths. The second carries no new address or command.',''],
    hints:['Compare the packets in Full capture, then inspect the second one in Detail.','The second leader is followed by about 2.27 ms of silence and just one short burst.'],
    proof:'The second transmission contains the leader, a roughly 4T gap, and one closing burst. The NEC reference decoder reads a repeat of the previous command, 0x45.',
    range:[11900,13800],guides:()=>captures.ir.channels['IR envelope'].filter(([i])=>i>=12106).map(e=>e[0]),pinNames:['ENV'],marker:'Repeat edges',axis:'ms',fullFirst:true
  }
};
const $ = id=>document.getElementById(id);
let active=Object.hasOwn(files,location.hash.slice(1))?location.hash.slice(1):'spi';
let full, hintIndex, guess, solved=new Set();
try { solved=new Set(JSON.parse(localStorage.getItem('pex.detective.solved.v1') || '[]').filter(k=>Object.hasOwn(files,k))); } catch {}
function renderIndex(){
  $('count').textContent=solved.size+' / 5';
  $('cases').replaceChildren(...Object.entries(files).map(([key,f])=>{
    const b=document.createElement('button');b.className='file';
    const name=document.createElement('strong'), detail=document.createElement('small'),tick=document.createElement('span');
    name.textContent=f.protocol;detail.textContent=f.short;tick.textContent=solved.has(key)?'✓':'';
    if(solved.has(key)) tick.setAttribute('aria-label','solved');
    if(key===active)b.setAttribute('aria-current','true');
    b.append(name,detail,tick);b.onclick=()=>go(key);return b;
  }));
}
function renderPlot(){
  const f=files[active],data=captures[active], [start,end]=full?[0,data.samples-1]:f.range;
  const channels=Object.entries(data.channels).map(([,v],i)=>[f.pinNames[i],v]);
  const format=t=>(t*data.stepUs/(f.axis==='ms'?1000:1)).toFixed(f.axis==='ms'?1:2);
  drawScope($('plot'),{channels,start,end,guides:$('guides').checked?f.guides():[],axis:format,description:f.protocol+' logic capture. A textual listing follows the plot.'});
  $('scale').textContent='Time / '+f.axis;
  $('focused').setAttribute('aria-pressed',String(!full));$('full').setAttribute('aria-pressed',String(full));
  $('edges').textContent=channels.map(([name,edges])=>{
    const changes=edges.filter(([t])=>t>start && t<=end).map(([t,v])=>format(t)+'→'+v);
    return name+' starts '+signalAt(edges,start)+'. Transitions ('+f.axis+' → level)\n'+changes.join('  ');
  }).concat([f.marker+' ('+f.axis+')\n'+f.guides().filter(t=>t>=start && t<=end).map(format).join('  ')]).join('\n\n');
}
function showAnswer(index){
  const f=files[active];guess=index;
  const ok=index===f.answer;
  if(ok){solved.add(active);try{localStorage.setItem('pex.detective.solved.v1',JSON.stringify([...solved]));}catch{}}
  $('feedback').textContent=(ok?'Solved. '+f.proof:f.misses[index]);
  if(ok){
    if(active==='led'){
      const chip=document.createElement('span');chip.className='pixel';chip.setAttribute('aria-hidden','true');
      $('feedback').prepend(chip);
    }
    const source=document.createElement('a');source.href='../sw/firmware/'+captures[active].program+'.pex';
    source.textContent='Inspect the firmware';$('feedback').append(' ',source);
  }
  [...$('choices').children].forEach((b,i)=>b.setAttribute('aria-pressed',String(i===guess)));
  $('next').replaceChildren();
  if(ok && solved.size<5){
    const b=document.createElement('button');b.className='btn primary';b.textContent='Open next unsolved case';
    b.onclick=()=>go(Object.keys(files).find(k=>!solved.has(k)));$('next').append(b);
  } else if(ok) $('next').textContent='All five cases solved.';
  renderIndex();
}
function openCase(){
  const f=files[active];full=!!f.fullFirst;hintIndex=0;guess=null;
  $('case-tag').textContent=f.protocol+' / Case '+(Object.keys(files).indexOf(active)+1);
  $('case-title').textContent=f.title;$('scenario').textContent=f.intro;$('question').textContent=f.question;
  $('choices').replaceChildren(...f.options.map((s,i)=>{
    const b=document.createElement('button');b.textContent=s;b.setAttribute('aria-pressed','false');b.onclick=()=>showAnswer(i);return b;
  }));
  $('feedback').textContent='';$('next').replaceChildren();$('hint-text').textContent='';$('hint').textContent='Show a hint';$('hint').disabled=false;$('readout').open=false;
  renderIndex();renderPlot();if(solved.has(active))showAnswer(f.answer);
}
function go(key){if(key===active)return;location.hash=key;}
window.addEventListener('hashchange',()=>{active=Object.hasOwn(files,location.hash.slice(1))?location.hash.slice(1):'spi';openCase();});
$('hint').onclick=()=>{const hs=files[active].hints;$('hint-text').textContent=hs[hintIndex++];$('hint').disabled=hintIndex===hs.length;$('hint').textContent=hintIndex===hs.length?'Both hints shown':'Show next hint';};
$('focused').onclick=()=>{full=false;renderPlot()};$('full').onclick=()=>{full=true;renderPlot()};$('guides').onchange=renderPlot;
window.addEventListener('resize',renderPlot);openCase();
