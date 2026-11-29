/* Анимация числовых счётчиков на главной: числа плавно «набегают» при появлении на экране. */
(() => {
  "use strict";

  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const counters = document.querySelectorAll("[data-count]");
  if (counters.length === 0 || reduceMotion) return;

  const easeOut = (t) => 1 - Math.pow(1 - t, 4);

  function animate(element) {
    const target = parseInt(element.dataset.count, 10);
    if (Number.isNaN(target)) return;
    const duration = 1400;
    const startedAt = performance.now();

    function frame(now) {
      const progress = Math.min((now - startedAt) / duration, 1);
      element.textContent = Math.round(target * easeOut(progress)).toLocaleString("ru-RU");
      if (progress < 1) window.requestAnimationFrame(frame);
    }
    element.textContent = "0";
    window.requestAnimationFrame(frame);
  }

  if ("IntersectionObserver" in window) {
    const observer = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          animate(entry.target);
          observer.unobserve(entry.target);
        }
      });
    }, { threshold: 0.4 });
    counters.forEach((element) => observer.observe(element));
  } else {
    counters.forEach(animate);
  }
})();
