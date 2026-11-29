/* Анимация полукруглых диаграмм прогресса при загрузке страницы.
   Разметка уже содержит правильное значение (работает без JS); скрипт сбрасывает дугу в 0
   и плавно доводит до значения, когда диаграмма попадает в видимую область (в том числе во вкладке профиля).
   Дальнейшие изменения (смена страницы) анимирует App.setGauge. */
(() => {
  "use strict";

  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const gauges = Array.from(document.querySelectorAll("[data-gauge]"));
  if (gauges.length === 0 || reduceMotion || !("IntersectionObserver" in window)) return;

  const targets = new Map();
  gauges.forEach((gauge) => {
    const fill = gauge.querySelector("[data-gauge-fill]");
    if (!fill) return;
    const target = parseFloat(fill.getAttribute("stroke-dasharray")) || 0;
    if (target <= 0) return;
    targets.set(gauge, target);
    fill.setAttribute("stroke-dasharray", "0 100");
    const number = gauge.querySelector("[data-gauge-value]");
    if (number) { number.textContent = "0%"; number.dataset.current = "0"; }
  });

  const observer = new IntersectionObserver((entries) => {
    entries.forEach((entry) => {
      if (!entry.isIntersecting || !targets.has(entry.target)) return;
      observer.unobserve(entry.target);
      const target = targets.get(entry.target);
      window.setTimeout(() => window.App.setGauge(entry.target, target), 150);
    });
  }, { threshold: 0.4 });

  targets.forEach((value, gauge) => observer.observe(gauge));
})();
