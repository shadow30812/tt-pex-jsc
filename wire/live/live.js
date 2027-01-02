const get = id => document.getElementById(id)
const form = document.querySelector('form')

function trace(edges) {
  const ctx = document.querySelector('canvas').getContext('2d')
  const end = edges[edges.length - 1][0] + 5
  const x = t => 220 + 1230 * t / end
  ctx.clearRect(0, 0, 1500, 430)
  ctx.font = '25px monospace'
  for (let t = 0; t < end; t += 10 * Math.ceil(end / 100)) {
    ctx.fillStyle = '#37535b'
    ctx.fillRect(x(t), 10, 2, 370)
    ctx.fillStyle = '#b5cacf'
    ctx.fillText(t, x(t)-10, 410)
  }
  const pins = ['G15 SELECT','G14 CLK','G13 CMD','G10 BUSY','G9  READY','G8  DATA']
  pins.forEach((pin, i) => {
    let y = 55 + 63*i
    ctx.fillStyle = ctx.strokeStyle = i < 3 ? '#75e3be' : '#ffd483'
    ctx.fillText(pin, 22, y-6)
    ctx.lineWidth = 3
    ctx.beginPath()
    ctx.moveTo(x(0), y)
    for (const [t, out, input] of edges) {
      ctx.lineTo(x(t), y)
      const bit = ((out << 3 | input) >> (5-i)) & 1
      y = 55 + 63*i - 34*bit
      ctx.lineTo(x(t), y)
    }
    ctx.lineTo(x(end), y)
    ctx.stroke()
  })
  let prev = 0
  const bits = n => n.toString(2).padStart(3,'0').split('').join('   ')
  get('table').textContent = 'cycle   SEL CLK CMD BSY RDY DAT   rising CLK\n' +
    edges.map(([t,out,input]) => {
      let sample = ''
      if ((out & 2) && !(prev & 2))
        sample = input & 2 ? 'reply '+(input & 1) : 'command '+(out & 1)
      prev = out
      return String(t).padStart(5)+'    '+bits(out)+'   '+bits(input)+'    '+sample
    }).join('\n')
}

form.oninput = () => {
  get('results').hidden = true
  get('status').textContent = 'Run to update the trace.'
}
form.onsubmit = async event => {
  event.preventDefault()
  get('results').hidden = true
  get('status').textContent = 'Running cycle model…'
  const params = {selector:get('selector').valueAsNumber, data:get('data').valueAsNumber,
                  fault:get('fault').value}
  // Keep the declaration verbatim so duplicate keys reach the server.
  const body = JSON.stringify(params).slice(0,-1)+',"spec":'+get('spec').value+'}'
  for (const field of form.elements) field.disabled = true
  try {
    const response = await fetch('/run', {method:'POST', headers:{'Content-Type':'application/json'}, body})
    const result = await response.json()
    if (!response.ok) throw Error(result)
    const {value,attempts,report,sources,edges} = result
    get('result').textContent = 'I²C read  0x'+value.toString(16).padStart(2,'0').toUpperCase()
    get('stats').textContent = attempts+' attempt(s) · last SELECT falls at cycle '+
      edges.filter(([t,p],i) => !p && i && edges[i-1][1] & 4).pop()[0]+
      ' · delivery bound '+report.bound_cycles+' < '+report.deadline_cycles+' cycles'
    sources.forEach((src,i) => {
      get('e'+i).textContent = 'E'+i+' · '+report.roles[i]+' · '+report.words[i]+'/64'
      get('src'+i).textContent = src
    })
    trace(edges)
    get('status').textContent = 'Peer assertions passed'
    get('results').hidden = false
  } catch (err) {
    get('status').textContent = err.message
  } finally {
    for (const field of form.elements) field.disabled = false
  }
}
form.requestSubmit()
