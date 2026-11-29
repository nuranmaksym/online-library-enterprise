/* «Цитаты читателей»: добавление и удаление без перезагрузки страницы.
   Раздел [data-quotes] хранит data-api (/api/books/<id>/quotes/), data-delete-template (/api/quotes/0/),
   data-me (id пользователя), data-staff и data-book-pages. */
(() => {
  "use strict";

  const root = document.querySelector("[data-quotes]");
  if (!root) return;

  const list = root.querySelector("[data-quote-list]");
  const counter = root.querySelector("[data-quotes-count]");
  const empty = root.querySelector("[data-quotes-empty]");
  const form = root.querySelector("[data-quote-form]");
  const errorBox = root.querySelector("[data-quote-error]");
  const pages = Number(root.dataset.bookPages) || 0;

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function refresh() {
    const total = list.querySelectorAll("[data-quote-id]").length;
    if (counter) counter.textContent = String(total);
    if (empty) empty.hidden = total > 0;
  }

  function formatDate(iso) {
    const date = iso ? new Date(iso) : new Date();
    return date.toLocaleDateString("ru-RU", { day: "numeric", month: "long", year: "numeric" }).replace(/\s?г\.$/, "");
  }

  /** Строит элемент цитаты (та же разметка, что в шаблоне books/_quotes.html). Текст вставляется как textContent. */
  function build(quote) {
    const item = el("li", "quote");
    item.dataset.quoteId = quote.id;
    const text = el("blockquote", "quote__text");
    quote.text.split("\n").forEach((line, index) => {
      if (index) text.append(document.createElement("br"));
      text.append(document.createTextNode(line));
    });
    const meta = el("div", "quote__meta");
    const avatar = el("span", "avatar avatar--xs", (quote.user || "?").charAt(0).toUpperCase());
    avatar.setAttribute("aria-hidden", "true");
    meta.append(avatar, el("span", "quote__user", quote.user));
    if (quote.page) meta.append(el("span", "tag tag--pages", `стр. ${quote.page}`));
    meta.append(el("span", "quote__date", formatDate(quote.created_at)));
    const remove = el("button", "icon-btn icon-btn--danger quote__delete");
    remove.type = "button";
    remove.title = "Удалить цитату";
    remove.setAttribute("aria-label", "Удалить цитату");
    remove.dataset.quoteDelete = "";
    const icon = el("i", "bi bi-trash3");
    icon.setAttribute("aria-hidden", "true");
    remove.append(icon);
    meta.append(remove);
    item.append(text, meta);
    return item;
  }

  if (form) {
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      errorBox.textContent = "";
      const text = form.elements.text.value.trim();
      const pageValue = form.elements.page.value.trim();
      if (text.length < 3) { errorBox.textContent = "Цитата слишком короткая: хотя бы 3 символа."; return; }
      if (pageValue && (!/^\d+$/.test(pageValue) || Number(pageValue) < 1)) { errorBox.textContent = "Номер страницы должен быть целым числом от 1."; return; }
      if (pages && pageValue && Number(pageValue) > pages) { errorBox.textContent = `В книге всего ${pages} стр.`; return; }
      if (form.classList.contains("is-busy")) return;

      form.classList.add("is-busy");
      const body = { text };
      if (pageValue) body.page = Number(pageValue);
      const result = await window.App.api(root.dataset.api, { method: "POST", body });
      form.classList.remove("is-busy");

      if (!result.ok) {
        errorBox.textContent = window.App.errorText(result);
        return;
      }
      list.prepend(build(result.data));
      form.reset();
      refresh();
      window.Toasts.show("success", "Цитата сохранена.");
    });
  }

  list.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-quote-delete]");
    if (!button) return;
    const item = button.closest("[data-quote-id]");
    if (!item || item.classList.contains("is-busy") || !window.confirm("Удалить эту цитату?")) return;

    item.classList.add("is-busy");
    const url = root.dataset.deleteTemplate.replace("/0/", `/${item.dataset.quoteId}/`);
    const result = await window.App.api(url, { method: "DELETE" });
    item.classList.remove("is-busy");

    if (!result.ok) {
      window.Toasts.show(result.status === 401 ? "warning" : "danger", window.App.errorText(result));
      return;
    }
    item.remove();
    refresh();
    window.Toasts.show("success", "Цитата удалена.");
  });
})();
