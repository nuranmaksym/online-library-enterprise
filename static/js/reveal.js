/* Плавное появление карточек при прокрутке (IntersectionObserver).
   Класс .reveal добавляется скриптом, поэтому без JavaScript (и при prefers-reduced-motion) всё видно сразу.
   Карточки в одной «волне» появляются с небольшой задержкой друг за другом. */
(() => {
  "use strict";

  const SELECTOR = [
    ".book-card", ".author-card", ".shelf-item", ".stat", ".block-card", ".side-card",
    ".quote", ".review", ".cta", ".empty-state", ".carousel-row__item",
  ].join(",");
  const STEP = 60;      // мс между соседними карточками
  const MAX_DELAY = 360;
  const CLEANUP = 900;  // после анимации класс снимается, чтобы не мешать эффекту наведения

  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (reduceMotion || !("IntersectionObserver" in window)) return;

  const observer = new IntersectionObserver((entries) => {
    const visible = entries.filter((entry) => entry.isIntersecting);
    visible.forEach((entry, index) => {
      const node = entry.target;
      observer.unobserve(node);
      node.style.setProperty("--reveal-delay", `${Math.min(index * STEP, MAX_DELAY)}ms`);
      window.requestAnimationFrame(() => node.classList.add("is-visible"));
      window.setTimeout(() => {
        node.classList.remove("reveal", "is-visible");
        node.style.removeProperty("--reveal-delay");
      }, CLEANUP + MAX_DELAY);
    });
  }, { threshold: 0.08, rootMargin: "0px 0px -4% 0px" });

  function watch(root) {
    const nodes = root.matches && root.matches(SELECTOR) ? [root] : [];
    root.querySelectorAll(SELECTOR).forEach((node) => nodes.push(node));
    nodes.forEach((node) => {
      if (node.classList.contains("reveal") || node.dataset.noReveal !== undefined) return;
      node.classList.add("reveal");
      observer.observe(node);
    });
  }

  watch(document.body);
  window.Reveal = { watch }; // для карточек, добавленных скриптами (новая рецензия, цитата)
})();
