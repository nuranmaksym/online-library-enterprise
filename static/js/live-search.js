/* Живой поиск: подсказки при вводе в поле с атрибутом data-live-search.
   От 2 символов, задержка 250 мс, запрос GET /api/books/?search=... (первые 5 результатов).
   В подсказке: мини-обложка, название, автор и пастельный тег жанра.
   Управление с клавиатуры: стрелки, Enter, Escape. Весь текст выводится через textContent, адреса обложек
   проверяются (только http/https), поэтому внедрить разметку или javascript: через название книги нельзя. */
(() => {
  "use strict";

  const MIN_LENGTH = 2;
  const DELAY = 250;
  const TONES = ["#7A2E3E", "#1E3A8A", "#1F6B52", "#55356F", "#8A5530", "#1F6571"];
  const GENRE_TONES = ["lav", "mint", "peach", "sky"];
  const LIMIT = 5;
  let uid = 0;

  /** Возвращает безопасный адрес картинки или пустую строку. */
  function safeImageUrl(raw) {
    if (!raw) return "";
    try {
      const url = new URL(raw, window.location.href);
      return url.protocol === "http:" || url.protocol === "https:" ? url.href : "";
    } catch (error) {
      return "";
    }
  }

  function thumb(book) {
    const wrap = el("span", "live-search__thumb");
    wrap.setAttribute("aria-hidden", "true");
    wrap.style.background = TONES[Number(book.id) % TONES.length];
    const src = safeImageUrl(book.cover_url);
    if (src) {
      const img = el("img");
      img.src = src;
      img.alt = "";
      img.loading = "lazy";
      img.addEventListener("error", () => img.remove()); // остаётся цветной корешок
      wrap.append(img);
    }
    return wrap;
  }

  function genreTag(book) {
    if (!book.genre || !book.genre_display) return null;
    let sum = 0;
    for (const char of String(book.genre)) sum += char.charCodeAt(0);
    return el("span", `tag tag--${GENRE_TONES[sum % GENRE_TONES.length]}`, book.genre_display);
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function highlight(container, text, query) {
    const index = text.toLowerCase().indexOf(query.toLowerCase());
    if (index < 0) { container.textContent = text; return; }
    const mark = el("mark", "", text.slice(index, index + query.length));
    container.append(text.slice(0, index), mark, text.slice(index + query.length));
  }

  function setup(root) {
    const input = root.querySelector("input");
    const list = root.querySelector(".live-search__list");
    if (!input || !list) return;

    const apiUrl = root.dataset.api;
    const detailUrl = root.dataset.detailUrl; // /books/0/
    const catalogUrl = root.dataset.catalogUrl;
    const id = `live-search-${++uid}`;
    list.id = id;
    input.setAttribute("role", "combobox");
    input.setAttribute("aria-autocomplete", "list");
    input.setAttribute("aria-controls", id);
    input.setAttribute("aria-expanded", "false");
    input.setAttribute("autocomplete", "off");

    let timer = null;
    let controller = null;
    let active = -1;

    const items = () => Array.from(list.querySelectorAll("[role=option]"));

    function close() {
      list.hidden = true;
      input.setAttribute("aria-expanded", "false");
      input.removeAttribute("aria-activedescendant");
      active = -1;
    }

    function open() {
      list.hidden = false;
      input.setAttribute("aria-expanded", "true");
    }

    function setActive(index) {
      const options = items();
      options.forEach((option, i) => option.classList.toggle("is-active", i === index));
      active = index;
      if (index >= 0 && options[index]) input.setAttribute("aria-activedescendant", options[index].id);
      else input.removeAttribute("aria-activedescendant");
    }

    function status(text) {
      list.replaceChildren(el("li", "live-search__status", text));
      open();
    }

    function render(query, payload) {
      const results = payload.results || [];
      if (results.length === 0) { status(`По запросу «${query}» ничего не найдено`); return; }
      const nodes = results.slice(0, LIMIT).map((book, index) => {
        const li = el("li", "live-search__item");
        li.setAttribute("role", "option");
        li.id = `${id}-opt-${index}`;
        const link = el("a");
        link.href = detailUrl.replace("/0/", `/${Number(book.id)}/`);
        const text = el("span", "live-search__text");
        const title = el("span", "live-search__title");
        highlight(title, book.title, query);
        const author = book.author_detail ? book.author_detail.full_name : "";
        const meta = el("span", "live-search__meta", [author, book.language_display, book.published_year].filter(Boolean).join(" · "));
        text.append(title, meta);
        link.append(thumb(book), text);
        const tag = genreTag(book);
        if (tag) link.append(tag);
        li.append(link);
        return li;
      });
      const more = el("li", "live-search__more");
      more.setAttribute("role", "option");
      more.id = `${id}-opt-more`;
      const moreLink = el("a", "", `Все результаты: ${payload.count}`);
      moreLink.href = `${catalogUrl}?q=${encodeURIComponent(query)}`;
      more.append(moreLink);
      list.replaceChildren(...nodes, more);
      setActive(-1);
      open();
    }

    async function search(query) {
      if (controller) controller.abort();
      controller = new AbortController();
      status("Ищем…");
      try {
        const result = await window.App.api(`${apiUrl}?search=${encodeURIComponent(query)}`, { signal: controller.signal });
        if (input.value.trim() !== query) return; // пользователь уже ввёл другой текст
        if (!result.ok) { status("Поиск временно недоступен"); return; }
        render(query, result.data);
      } catch (error) {
        /* запрос отменён новым вводом */
      }
    }

    input.addEventListener("input", () => {
      window.clearTimeout(timer);
      const query = input.value.trim();
      if (query.length < MIN_LENGTH) {
        if (controller) controller.abort();
        close();
        return;
      }
      timer = window.setTimeout(() => search(query), DELAY);
    });

    input.addEventListener("keydown", (event) => {
      const options = items();
      if (event.key === "Escape") { close(); return; }
      if (list.hidden || options.length === 0) return;
      if (event.key === "ArrowDown") { event.preventDefault(); setActive((active + 1) % options.length); }
      else if (event.key === "ArrowUp") { event.preventDefault(); setActive((active - 1 + options.length) % options.length); }
      else if (event.key === "Enter" && active >= 0) {
        event.preventDefault();
        const link = options[active].querySelector("a");
        if (link) window.location.assign(link.href);
      }
    });

    input.addEventListener("focus", () => {
      if (input.value.trim().length >= MIN_LENGTH && list.children.length > 0) open();
    });
    document.addEventListener("click", (event) => { if (!root.contains(event.target)) close(); });
  }

  document.querySelectorAll("[data-live-search]").forEach(setup);
})();
