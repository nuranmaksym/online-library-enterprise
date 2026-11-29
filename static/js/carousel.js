/* Карусель «Похожие книги»: кнопки прокручивают ряд на ширину видимой области, ряд также листается пальцем и стрелками. */
(() => {
  "use strict";

  document.querySelectorAll("[data-carousel]").forEach((root) => {
    const track = root.querySelector("[data-carousel-track]");
    const prev = root.querySelector("[data-carousel-prev]");
    const next = root.querySelector("[data-carousel-next]");
    if (!track) return;

    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const step = () => Math.max(track.clientWidth * 0.85, 200);
    const scrollBy = (direction) => track.scrollBy({ left: direction * step(), behavior: reduce ? "auto" : "smooth" });

    function update() {
      const max = track.scrollWidth - track.clientWidth - 2;
      if (prev) prev.disabled = track.scrollLeft <= 2;
      if (next) next.disabled = track.scrollLeft >= max;
    }

    if (prev) prev.addEventListener("click", () => scrollBy(-1));
    if (next) next.addEventListener("click", () => scrollBy(1));
    track.addEventListener("scroll", () => window.requestAnimationFrame(update), { passive: true });
    track.addEventListener("keydown", (event) => {
      if (event.key === "ArrowRight") { event.preventDefault(); scrollBy(1); }
      if (event.key === "ArrowLeft") { event.preventDefault(); scrollBy(-1); }
    });
    window.addEventListener("resize", update);
    update();
  });
})();
