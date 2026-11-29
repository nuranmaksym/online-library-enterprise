/* Интерфейс: анимация счётчиков статистики и подсказки на иконках управления. */
(() => {
  "use strict";

  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function countUp(element) {
    const target = parseInt(element.dataset.count, 10);
    if (Number.isNaN(target) || reduceMotion) return;
    const duration = 1300;
    const start = performance.now();
    const tick = (now) => {
      const progress = Math.min((now - start) / duration, 1);
      const eased = 1 - Math.pow(1 - progress, 4);
      element.textContent = Math.round(target * eased).toLocaleString("ru-RU");
      if (progress < 1) requestAnimationFrame(tick);
    };
    element.textContent = "0";
    requestAnimationFrame(tick);
  }

  function init() {
    const counters = document.querySelectorAll("[data-count]");
    if ("IntersectionObserver" in window) {
      const observer = new IntersectionObserver((entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            countUp(entry.target);
            observer.unobserve(entry.target);
          }
        });
      }, { threshold: 0.4 });
      counters.forEach((el) => observer.observe(el));
    } else {
      counters.forEach(countUp);
    }

    if (window.bootstrap) {
      document.querySelectorAll("[data-bs-toggle='tooltip']").forEach((el) => new window.bootstrap.Tooltip(el));
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
