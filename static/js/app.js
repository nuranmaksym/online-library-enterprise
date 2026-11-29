/* Общие помощники: CSRF-токен и обращение к JSON-API с сессионной аутентификацией. */
(() => {
  "use strict";

  function csrfToken() {
    const meta = document.querySelector("meta[name=csrf-token]");
    return meta ? meta.content : "";
  }

  /** Запрос к API. Возвращает {ok, status, data}; сетевые ошибки превращаются в status 0. */
  async function api(url, { method = "GET", body, signal } = {}) {
    const headers = { Accept: "application/json", "X-CSRFToken": csrfToken() };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    try {
      const response = await fetch(url, {
        method,
        headers,
        signal,
        credentials: "same-origin",
        body: body === undefined ? undefined : JSON.stringify(body),
      });
      let data = null;
      if (response.status !== 204) {
        try { data = await response.json(); } catch (parseError) { /* тело не JSON */ }
      }
      return { ok: response.ok, status: response.status, data };
    } catch (error) {
      if (error.name === "AbortError") throw error;
      return { ok: false, status: 0, data: null };
    }
  }

  /** Понятный текст ошибки для уведомления. */
  function errorText(result, fallback = "Не удалось выполнить действие. Попробуйте ещё раз.") {
    if (result.status === 0) return "Нет связи с сервером. Проверьте подключение.";
    if (result.status === 401) return "Войдите в аккаунт, чтобы выполнить это действие.";
    const error = result.data && result.data.error;
    if (error && error.fields) {
      const first = Object.values(error.fields).flat()[0];
      if (first) return String(first);
    }
    return (error && error.message) || fallback;
  }

  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const formatPercent = (value) => `${String(Math.round(value * 10) / 10).replace(".", ",")}%`;

  /** Плавно меняет число в центре диаграммы от текущего значения к новому. */
  function tweenNumber(gauge, number, to) {
    const from = parseFloat(number.dataset.current !== undefined ? number.dataset.current : number.textContent.replace(",", "."));
    const start = Number.isNaN(from) ? to : from;
    window.cancelAnimationFrame(gauge._gaugeFrame || 0);
    if (reduceMotion || start === to) {
      number.textContent = formatPercent(to);
      number.dataset.current = String(to);
      return;
    }
    const duration = 700;
    const startedAt = performance.now();
    const frame = (now) => {
      const t = Math.min((now - startedAt) / duration, 1);
      const eased = 1 - Math.pow(1 - t, 3);
      const current = start + (to - start) * eased;
      number.textContent = formatPercent(t < 1 ? Math.round(current) : to);
      number.dataset.current = String(t < 1 ? current : to);
      if (t < 1) gauge._gaugeFrame = window.requestAnimationFrame(frame);
    };
    gauge._gaugeFrame = window.requestAnimationFrame(frame);
  }

  /** Обновляет полукруглый индикатор [data-gauge]: длину дуги (CSS-переход), число и подпись для скринридеров. */
  function setGauge(gauge, percent) {
    if (!gauge) return;
    const value = Math.max(0, Math.min(100, Number(percent) || 0));
    const fill = gauge.querySelector("[data-gauge-fill]");
    if (fill) fill.setAttribute("stroke-dasharray", `${value} 100`);
    const number = gauge.querySelector("[data-gauge-value]");
    if (number) tweenNumber(gauge, number, value);
    const label = gauge.querySelector("[data-gauge-label]");
    gauge.setAttribute("aria-label", `${label ? label.textContent : ""}: ${formatPercent(value)}`);
  }

  window.App = { api, errorText, csrfToken, setGauge };
})();
