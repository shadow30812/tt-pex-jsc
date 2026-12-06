'use strict';
const $=id=>document.getElementById(id);
let trace=bridgeData.cases.find(c=>c.byte===0x96), cycle=trace.handoff, close=false;
let frame=0,playing=false,previousTime=0;
const lastCycle=bridgeData.cycles-1;
function stages(){
  return [
    [trace.start,'UART start','The stimulus pulls G8 low for the start bit. Engine 0 waits for the data window.'],
    [trace.uartSamples[0],'First UART sample','Engine 0 samples eight data bits, low bit first. The filled cells show the values it has already read.'],
    [trace.handoff,'FIFO handoff','The eighth UART sample completes the shift register. The chain commits 0x'+trace.fifoWord.toString(16).toUpperCase().padStart(4,'0')+' directly to engine 1’s TX FIFO.'],
    [trace.pull,'SPI engine pulls','One model cycle later, engine 1 takes the word. Its upper byte is ready to shift onto MOSI.'],
    [trace.spiSamples[0],'First SPI sample','On each rising edge of SCK, the target samples MOSI. The highest bit goes first.'],
    [trace.stopCenter,'UART stop center','The UART stop bit is high at its nominal center. SPI is already shifting the same byte onto G15.'],
    [trace.end,'Transfer complete','The SPI decoder recovered 0x'+trace.hex+' from eight rising clock edges. The host made zero register accesses during the transfer.']
  ];
}
function bits(el,values,count){
  const place=$(el);
  if(!place.children.length)for(let i=0;i<8;i++)place.append(document.createElement('i'));
  [...place.children].forEach((b,i)=>{b.textContent=i<count?values[i]:'·';b.className=i<count?'seen':'';});
  place.setAttribute('aria-label',count+' of eight bits sampled: '+values.slice(0,count).join(' '));
}
function setCycle(value){
  cycle=Math.max(0,Math.min(lastCycle,Math.floor(value)));
  if(!playing)$('play').textContent=cycle===lastCycle?'Replay':'Play';
  $('position').value=cycle;$('clock').textContent=cycle+' / '+lastCycle;
  const uart=trace.uartSamples,spi=trace.spiSamples;
  const received=uart.filter(t=>t<=cycle).length,sent=spi.filter(t=>t<=cycle).length;
  bits('incoming',uart.map(t=>signalAt(trace.channels.uart,t)),received);
  bits('outgoing',spi.map(t=>signalAt(trace.channels.mosi,t)),sent);
  $('receive').dataset.active=cycle>=trace.start && cycle<=trace.handoff;
  $('fifo').dataset.active=cycle>=trace.handoff && cycle<trace.pull;
  $('transmit').dataset.active=cycle>=trace.pull && cycle<=trace.end;
  $('fifo-value').textContent=cycle<trace.handoff?'····':'0x'+trace.fifoWord.toString(16).toUpperCase().padStart(4,'0');
  $('fifo-state').textContent=cycle<trace.handoff?'Waiting for a word':cycle<trace.pull?'1 word queued':'Word pulled · FIFO empty';
  const events=stages(),index=events.findLastIndex(e=>e[0]<=cycle);
  const [,title,detail]=events[index]||[0,'Ready to receive','Both programs are loaded. The host has assigned the pins and enabled the chain. The UART line idles high.'];
  $('phase').textContent=title;$('observation').textContent=detail;
  [...$('events').children].forEach((b,i)=>{if(index===i)b.setAttribute('aria-current','step');else b.removeAttribute('aria-current')});
  renderScope();
}
function renderScope(){
  const start=close?trace.handoff-8:0,end=close?trace.end+12:lastCycle;
  const ch=trace.channels;
  drawScope($('plot'),{channels:[['UART',ch.uart],['SCK',ch.sck],['MOSI',ch.mosi],['CS_N',ch.cs]],start,end,cursor:cycle,
    guides:close?trace.spiSamples:[],axis:t=>String(Math.round(t)),description:'UART input and three SPI pins. Selected cycle '+cycle+'.'});
  $('whole').setAttribute('aria-pressed',String(!close));$('close').setAttribute('aria-pressed',String(close));
}
function renderEvents(){
  $('events').replaceChildren(...stages().map(([t,title])=>{
    const b=document.createElement('button'),label=document.createElement('span'),num=document.createElement('code');
    label.textContent=title;num.textContent=t;b.append(label,num);b.onclick=()=>{stop();if(close && (t<trace.handoff-8||t>trace.end+12))close=false;setCycle(t)};return b;
  }));
}
function stop(){playing=false;cancelAnimationFrame(frame);$('play').textContent=cycle>=lastCycle?'Replay':'Play';}
function step(time){
  if(!playing)return;
  if(!previousTime)previousTime=time;
  // Slow the short SPI burst down enough for individual bits to be inspected.
  const period=cycle<trace.handoff-40?210:cycle<trace.end+15?46:260;
  const elapsed=time-previousTime;
  if(elapsed>=32){setCycle(cycle+Math.max(1,Math.round(Math.min(elapsed,90)*period/1000)));previousTime=time;}
  if(cycle>=lastCycle){stop();return;}
  frame=requestAnimationFrame(step);
}
function play(){
  stop();if(cycle>=lastCycle)setCycle(0);previousTime=0;playing=true;$('play').textContent='Pause';frame=requestAnimationFrame(step);
}
function send(){
  const byte=parseInt($('hex').value,16);
  trace=bridgeData.cases.find(c=>c.byte===byte);
  $('hex').value=trace.hex;close=false;renderEvents();setCycle(0);play();
}
$('sender').onsubmit=e=>{e.preventDefault();send();};
document.querySelectorAll('[data-byte]').forEach(b=>b.onclick=()=>{$('hex').value=b.dataset.byte;send()});
$('position').oninput=e=>{stop();setCycle(Number(e.target.value));};
$('play').onclick=()=>playing?stop():play();$('whole').onclick=()=>{close=false;renderScope()};
$('close').onclick=()=>{close=true;if(cycle<trace.handoff-8||cycle>trace.end+12){stop();setCycle(trace.handoff)}else renderScope()};
document.addEventListener('visibilitychange',()=>{if(document.hidden)stop()});
window.addEventListener('resize',renderScope);renderEvents();setCycle(cycle);
