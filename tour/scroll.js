// On a phone the canvas covers the top 45 % of the screen, so the band sits lower there.
const BAND = matchMedia("(max-width: 800px)").matches ? "-62% 0px -28% 0px" : "-45% 0px -45% 0px";

// The step crossing the middle of the screen is the active one; the view follows it both ways.
export function watchSteps(onStep) {
  const steps = [...document.querySelectorAll(".step")];
  let current = null;
  const io = new IntersectionObserver((entries) => {
    for (const e of entries) {
      if (!e.isIntersecting) continue;
      const id = e.target.dataset.step;
      if (id === current) continue;
      current = id;
      steps.forEach((s) => s.classList.toggle("active", s === e.target));
      onStep(id);
    }
  }, { rootMargin: BAND });
  steps.forEach((s) => io.observe(s));
  // first load: the step nearest the middle, without animation
  const mid = innerHeight * (BAND.startsWith("-62") ? 0.67 : 0.5);
  const near = steps.reduce((a, s) => {
    const r = s.getBoundingClientRect();
    const d = Math.abs((r.top + r.bottom) / 2 - mid);
    return d < a.d ? { s, d } : a;
  }, { s: steps[0], d: Infinity }).s;
  return near.dataset.step;
}

// contents strip: bold the part on screen, click to jump
export function watchParts() {
  const links = [...document.querySelectorAll("#contents a")];
  const io = new IntersectionObserver((entries) => {
    for (const e of entries) {
      if (!e.isIntersecting) continue;
      const part = e.target.dataset.part;
      links.forEach((a) => a.classList.toggle("on", a.dataset.part === part));
    }
  }, { rootMargin: "-45% 0px -45% 0px" });
  document.querySelectorAll("[data-part]:not(a)").forEach((s) => io.observe(s));
}
