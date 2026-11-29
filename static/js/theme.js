/* Переключатель темы «Светлая / Тёмная».
   Начальная тема выставляется встроенным скриптом в <head> (до отрисовки), поэтому страница не мигает.
   Здесь только обработка кликов, сохранение выбора и синхронизация между вкладками. */
(() => {
  "use strict";

  const KEY = "library-theme";
  const COLORS = { light: "#1E293B", dark: "#1E293B" }; // шапка сайта тёмно-синяя в обеих темах
  const root = document.documentElement;

  function current() {
    return root.getAttribute("data-bs-theme") === "dark" ? "dark" : "light";
  }

  function paint(theme) {
    root.setAttribute("data-bs-theme", theme);
    root.dataset.theme = theme;
    const meta = document.querySelector("meta[name=theme-color]");
    if (meta) meta.setAttribute("content", COLORS[theme]);
    document.querySelectorAll("[data-theme-set]").forEach((button) => {
      button.setAttribute("aria-pressed", String(button.dataset.themeSet === theme));
    });
  }

  function apply(theme, { save = true } = {}) {
    root.classList.add("theme-switching");
    paint(theme);
    window.setTimeout(() => root.classList.remove("theme-switching"), 300);
    if (!save) return;
    try { localStorage.setItem(KEY, theme); } catch (error) { /* приватный режим: тема действует до закрытия вкладки */ }
  }

  document.addEventListener("click", (event) => {
    const button = event.target.closest("[data-theme-set]");
    if (button) apply(button.dataset.themeSet);
  });

  window.addEventListener("storage", (event) => {
    if (event.key === KEY && (event.newValue === "dark" || event.newValue === "light")) {
      apply(event.newValue, { save: false });
    }
  });

  paint(current());
})();
