/* Отправка форм через fetch: ошибки валидации показываются под полями без перезагрузки страницы.
   Форма включается атрибутом data-ajax. Для форм, которые работают через API, заданы
   data-endpoint, data-method, data-success (адрес перехода, {id} подставляется из ответа) и data-flash.
   Без JavaScript формы продолжают работать обычной отправкой. */
(() => {
  "use strict";

  const ALL = "__all__";

  const csrfToken = (form) => {
    const input = form.querySelector("input[name=csrfmiddlewaretoken]");
    return input ? input.value : "";
  };

  function clearErrors(form) {
    form.querySelectorAll(".is-invalid").forEach((el) => el.classList.remove("is-invalid"));
    form.querySelectorAll("[data-error-for]").forEach((el) => {
      el.textContent = "";
    });
  }

  function showErrors(form, fields) {
    let firstInvalid = null;
    Object.entries(fields).forEach(([rawName, value]) => {
      const name = rawName === "non_field_errors" ? ALL : rawName;
      const text = Array.isArray(value) ? value.join(" ") : String(value);
      const slot = form.querySelector(`[data-error-for="${CSS.escape(name)}"]`);
      const input = name === ALL ? null : form.querySelector(`[name="${CSS.escape(name)}"]`);
      if (input) {
        input.classList.add("is-invalid");
        if (!firstInvalid && input.type !== "hidden") firstInvalid = input;
      }
      if (slot) {
        slot.textContent = text;
      } else {
        window.Toasts.show("danger", text); // поля нет на форме: показываем уведомлением
      }
    });
    if (firstInvalid) firstInvalid.focus();
  }

  function navigate(target) {
    const url = new URL(target, window.location.href);
    const samePage = url.pathname === window.location.pathname && url.search === window.location.search;
    if (samePage) {
      window.location.hash = url.hash;
      window.location.reload();
    } else {
      window.location.assign(url.href);
    }
  }

  function setBusy(button, busy) {
    if (!button) return;
    if (busy) {
      button.dataset.label = button.textContent;
      button.disabled = true;
      const spinner = document.createElement("span");
      spinner.className = "spinner-border spinner-border-sm me-2";
      spinner.setAttribute("aria-hidden", "true");
      button.replaceChildren(spinner, document.createTextNode("Отправка"));
    } else {
      button.disabled = false;
      if (button.dataset.label) button.textContent = button.dataset.label;
    }
  }

  async function submit(form, event) {
    event.preventDefault();
    if (form.dataset.busy) return;
    form.dataset.busy = "1";
    const button = form.querySelector("[type=submit]");
    clearErrors(form);
    setBusy(button, true);
    let leaving = false;

    try {
      const response = await fetch(form.dataset.endpoint || form.action, {
        method: (form.dataset.method || form.method || "POST").toUpperCase(),
        body: new FormData(form),
        headers: {
          "X-CSRFToken": csrfToken(form),
          "X-Requested-With": "XMLHttpRequest",
          Accept: "application/json",
        },
        credentials: "same-origin",
      });

      // Формы входа и регистрации: при успехе сервер отвечает редиректом
      if (response.redirected && response.ok) {
        leaving = true;
        window.location.assign(response.url);
        return;
      }

      const isJson = (response.headers.get("content-type") || "").includes("application/json");
      const payload = isJson ? await response.json() : null;

      if (response.ok) {
        const flash = form.dataset.flash;
        if (flash) window.Toasts.flashNextPage("success", flash);
        let target = form.dataset.success || "";
        if (payload && payload.id !== undefined) target = target.replace("{id}", payload.id);
        leaving = true;
        navigate(target || window.location.href);
        return;
      }

      const error = payload && payload.error;
      if (error && error.fields && Object.keys(error.fields).length > 0) {
        showErrors(form, error.fields);
      } else {
        window.Toasts.show("danger", (error && error.message) || "Не удалось выполнить запрос. Попробуйте ещё раз.");
      }
    } catch (networkError) {
      window.Toasts.show("danger", "Нет связи с сервером. Проверьте подключение и повторите попытку.");
    } finally {
      delete form.dataset.busy;
      if (!leaving) setBusy(button, false);
    }
  }

  document.querySelectorAll("form[data-ajax]").forEach((form) => {
    form.addEventListener("submit", (event) => submit(form, event));
  });
})();
