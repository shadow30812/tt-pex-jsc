// A row of gate symbols with the library cell that implements each and how often PEX uses it
// (counts from the final DEF).
const G = [
  ["inv_1", 611, `<path d="M8 8L30 20L8 32Z"/><circle cx="33.5" cy="20" r="3.5"/>`],
  ["nand2_1", 2418, `<path d="M8 8H20A12 12 0 0 1 20 32H8Z"/><circle cx="35.5" cy="20" r="3.5"/>`],
  ["nor2_1", 2529, `<path d="M6 8Q22 8 32 20Q22 32 6 32Q12 20 6 8Z"/><circle cx="35.5" cy="20" r="3.5"/>`],
  ["xor2_1", 285, `<path d="M10 8Q26 8 36 20Q26 32 10 32Q16 20 10 8Z"/><path d="M5 8Q11 20 5 32"/>`],
  ["a21oi_1", 2105, `<path d="M2 6H8A6 6 0 0 1 8 18H2Z"/><path d="M14 12Q26 12 32 22Q26 32 14 32Q18 22 14 12Z"/><circle cx="35.5" cy="22" r="3.5"/>`],
  ["mux2_1", 1004, `<path d="M10 4L30 12V28L10 36Z"/>`],
  ["dfrbpq_1", 1800, `<rect x="8" y="5" width="26" height="30"/><path d="M8 26L13 30L8 34"/>`],
];

export function drawGates(el) {
  el.innerHTML = G.map(([name, n, svg]) => `<figure class="gate">
    <svg viewBox="0 0 40 40" aria-hidden="true"><g class="gs">${svg}</g></svg>
    <figcaption>${name}<br><span>${n.toLocaleString()}</span></figcaption></figure>`).join("");
}
