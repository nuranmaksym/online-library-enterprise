/* «Моя полка»: статус чтения и прогресс без перезагрузки страницы.
   Корневой элемент [data-shelf] хранит data-book-id, data-item-id (id записи на полке, пусто, если книги нет),
   data-status и data-pages. Внутри: <select data-shelf-select> (статус), <form data-progress-form> (текущая страница),
   полукруглый индикатор [data-gauge] (страница книги) или полоска [data-shelf-progress] (карточка).
   Запросы: POST /api/bookshelf/ (добавить или сменить статус), DELETE /api/bookshelf/<id>/ (убрать),
   PATCH /api/bookshelf/<id>/progress/ (текущая страница).
   После успеха все элементы той же книги на странице синхронизируются, вызывается событие shelf:changed. */
(() => {
  "use strict";

  const LABELS = { want_to_read: "Хочу прочитать", reading: "Читаю сейчас", read: "Прочитано" };

  function controlsFor(bookId) {
    return document.querySelectorAll(`[data-shelf][data-book-id="${bookId}"]`);
  }

  /** Приводит внешний вид элемента к состоянию {itemId, status, page, percent}. */
  function render(root, state) {
    const { itemId, status, page, percent } = state;
    const pages = Number(root.dataset.pages) || 0;
    root.dataset.itemId = itemId || "";
    root.dataset.status = status || "";

    const select = root.querySelector("[data-shelf-select]");
    if (select) {
      select.value = status || "";
      const placeholder = select.querySelector("option[value='']");
      if (placeholder) {
        placeholder.textContent = status ? "Убрать с полки" : (select.dataset.labelOff || "＋ На полку");
      }
    }

    window.App.setGauge(root.querySelector("[data-gauge]"), percent);

    const hint = root.querySelector("[data-shelf-hint]");
    if (hint) hint.textContent = status ? (pages ? `стр. ${page} из ${pages}` : LABELS[status]) : "книги нет на полке";

    const form = root.querySelector("[data-progress-form]");
    if (form) {
      form.hidden = !status;
      const input = form.querySelector("[data-page-input]");
      if (input) input.value = page;
    }

    const bar = root.querySelector("[data-shelf-progress]");
    if (bar) {
      bar.hidden = !(status === "reading" || status === "read");
      const line = bar.querySelector(".progress-line");
      if (line) line.setAttribute("aria-valuenow", String(percent));
      const fill = bar.querySelector(".progress-line__fill");
      if (fill) fill.style.width = `${percent}%`;
      const text = bar.querySelector("[data-shelf-progress-text]");
      if (text) text.textContent = `${percent}%${pages && status === "reading" ? ` · ${page} из ${pages} стр.` : ""}`;
    }
  }

  function stateFrom(data) {
    return { itemId: data ? String(data.id) : "", status: data ? data.status : "", page: data ? data.current_page : 0, percent: data ? data.progress_percent : 0 };
  }

  function publish(root, state) {
    const bookId = root.dataset.bookId;
    controlsFor(bookId).forEach((control) => render(control, state));
    document.dispatchEvent(new CustomEvent("shelf:changed", { detail: { bookId, ...state } }));
  }

  async function change(root, status) {
    if (root.classList.contains("is-busy")) return;
    const itemId = root.dataset.itemId;
    const previous = root.dataset.status || "";
    const title = root.dataset.bookTitle || "Книга";
    const base = root.dataset.api;
    if (status === previous) return;

    root.classList.add("is-busy");
    let result;
    if (!status) {
      if (!itemId) { root.classList.remove("is-busy"); return; }
      result = await window.App.api(`${base}${itemId}/`, { method: "DELETE" });
    } else {
      result = await window.App.api(base, { method: "POST", body: { book: Number(root.dataset.bookId), status } });
    }
    root.classList.remove("is-busy");

    if (!result.ok) {
      const select = root.querySelector("[data-shelf-select]");
      if (select) select.value = previous; // возвращаем прежнее значение
      window.Toasts.show(result.status === 401 ? "warning" : "danger", window.App.errorText(result));
      return;
    }
    publish(root, status ? stateFrom(result.data) : stateFrom(null));
    window.Toasts.show("success", status ? `«${title}»: ${LABELS[status]}` : `«${title}» убрана с полки`);
  }

  async function saveProgress(form) {
    const root = form.closest("[data-shelf]");
    const input = form.querySelector("[data-page-input]");
    const error = form.querySelector("[data-progress-error]");
    const pages = Number(root.dataset.pages) || 0;
    const value = input.value.trim();
    error.textContent = "";

    if (!/^\d+$/.test(value)) { error.textContent = "Введите номер страницы целым числом."; return; }
    const page = Number(value);
    if (pages && page > pages) { error.textContent = `В книге всего ${pages} стр.`; return; }
    if (root.classList.contains("is-busy") || !root.dataset.itemId) return;

    root.classList.add("is-busy");
    const result = await window.App.api(`${root.dataset.api}${root.dataset.itemId}/progress/`, { method: "PATCH", body: { current_page: page } });
    root.classList.remove("is-busy");

    if (!result.ok) {
      error.textContent = window.App.errorText(result);
      return;
    }
    publish(root, stateFrom(result.data));
    const finished = result.data.status === "read";
    window.Toasts.show("success", finished ? "Книга прочитана целиком. Отличная работа!" : `Страница сохранена: ${result.data.progress_percent}%`);
  }

  document.addEventListener("change", (event) => {
    const select = event.target.closest("[data-shelf-select]");
    if (select) change(select.closest("[data-shelf]"), select.value);
  });

  document.addEventListener("submit", (event) => {
    const form = event.target.closest("[data-progress-form]");
    if (!form) return;
    event.preventDefault();
    saveProgress(form);
  });
})();
