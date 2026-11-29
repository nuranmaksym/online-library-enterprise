/* Всплывающие уведомления: сообщения Django и вызовы из JavaScript. */
(() => {
  "use strict";

  const FLASH_KEY = "library-flash";
  const ICONS = {
    success: "bi-check-circle-fill",
    danger: "bi-exclamation-octagon-fill",
    warning: "bi-exclamation-triangle-fill",
    info: "bi-info-circle-fill",
  };

  function show(level, text) {
    const stack = document.getElementById("toast-stack");
    if (!stack || !window.bootstrap) return;

    const toast = document.createElement("div");
    toast.className = `toast app-toast toast-${level}`;
    toast.setAttribute("role", level === "danger" ? "alert" : "status");
    toast.setAttribute("data-bs-delay", "5000");

    const row = document.createElement("div");
    row.className = "d-flex align-items-start";
    const body = document.createElement("div");
    body.className = "toast-body";
    const icon = document.createElement("i");
    icon.className = `bi ${ICONS[level] || ICONS.info} me-2`;
    icon.setAttribute("aria-hidden", "true");
    body.append(icon, document.createTextNode(text)); // textContent: без риска XSS

    const close = document.createElement("button");
    close.type = "button";
    close.className = "btn-close me-2 mt-2";
    close.setAttribute("data-bs-dismiss", "toast");
    close.setAttribute("aria-label", "Закрыть");

    row.append(body, close);
    toast.append(row);
    stack.append(toast);
    toast.addEventListener("hidden.bs.toast", () => toast.remove());
    window.bootstrap.Toast.getOrCreateInstance(toast).show();
  }

  function flashNextPage(level, text) {
    sessionStorage.setItem(FLASH_KEY, JSON.stringify({ level, text }));
  }

  function init() {
    if (!window.bootstrap) return;
    document.querySelectorAll("#toast-stack .toast").forEach((el) => {
      window.bootstrap.Toast.getOrCreateInstance(el).show();
      el.addEventListener("hidden.bs.toast", () => el.remove());
    });
    const raw = sessionStorage.getItem(FLASH_KEY);
    if (raw) {
      sessionStorage.removeItem(FLASH_KEY);
      try {
        const { level, text } = JSON.parse(raw);
        show(level, text);
      } catch (error) {
        /* повреждённое значение игнорируем */
      }
    }
  }

  let started = false;
  function start() {
    if (started) return;
    started = true;
    init();
  }

  window.Toasts = { show, flashNextPage };
  document.addEventListener("DOMContentLoaded", start);
  if (document.readyState !== "loading") start();
})();
