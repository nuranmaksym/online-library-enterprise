/* Рецензия без перезагрузки страницы: выбор оценки звёздами и отправка через fetch.
   Форма: <form data-review-form data-endpoint="/api/reviews/" data-edit-url="/reviews/0/edit/" data-delete-url="/reviews/0/delete/" data-like-url="/api/reviews/0/like/">.
   Без JavaScript форма продолжает работать обычной отправкой (action ведёт на reviews:add).
   Новая рецензия строится через DOM и textContent, поэтому текст автора не может внедрить разметку (XSS). */
(() => {
  "use strict";

  const form = document.querySelector("[data-review-form]");
  if (!form) return;

  const MIN_TEXT = 10;
  const MAX_TEXT = 2000;
  const section = document.getElementById("reviews");
  const RATING_WORDS = { 1: "1 — плохо", 2: "2 — слабо", 3: "3 — нормально", 4: "4 — хорошо", 5: "5 — отлично" };

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function icon(name) {
    const node = el("i", `bi ${name}`);
    node.setAttribute("aria-hidden", "true");
    return node;
  }

  function starsNode(value) {
    const wrap = el("span", "stars");
    wrap.setAttribute("role", "img");
    wrap.setAttribute("aria-label", `Оценка ${Number(value).toFixed(1).replace(".", ",")} из 5`);
    for (let i = 1; i <= 5; i += 1) {
      const full = value >= i - 0.25;
      const half = !full && value >= i - 0.75;
      wrap.append(icon(full ? "bi-star-fill" : half ? "bi-star-half" : "bi-star"));
    }
    return wrap;
  }

  /* ---------- Выбор оценки звёздами ---------- */
  function setupStars() {
    const field = form.querySelector('[data-field="rating"]');
    const select = field && field.querySelector("select");
    if (!field || !select) return;

    const picker = el("div", "star-picker");
    picker.setAttribute("role", "radiogroup");
    picker.setAttribute("aria-label", "Оценка от 1 до 5");
    const caption = el("span", "star-picker__caption", "Поставьте оценку");
    caption.setAttribute("aria-live", "polite");
    const buttons = [];

    function paint(upTo) {
      buttons.forEach((button, index) => button.classList.toggle("is-on", index < upTo));
    }
    function choose(value) {
      select.value = String(value);
      select.dispatchEvent(new Event("change", { bubbles: true }));
      buttons.forEach((button, index) => {
        button.setAttribute("aria-checked", String(index + 1 === value));
        button.tabIndex = index + 1 === value || (!value && index === 0) ? 0 : -1;
      });
      paint(value);
      caption.textContent = value ? RATING_WORDS[value] : "Поставьте оценку";
      select.classList.remove("is-invalid");
      const slot = form.querySelector('[data-error-for="rating"]');
      if (slot) slot.textContent = "";
    }

    for (let value = 1; value <= 5; value += 1) {
      const button = el("button", "star-picker__star");
      button.type = "button";
      button.setAttribute("role", "radio");
      button.setAttribute("aria-checked", "false");
      button.setAttribute("aria-label", RATING_WORDS[value]);
      button.append(icon("bi-star-fill"));
      button.addEventListener("click", () => choose(value));
      button.addEventListener("mouseenter", () => { paint(value); caption.textContent = RATING_WORDS[value]; });
      button.addEventListener("keydown", (event) => {
        const current = Number(select.value) || 0;
        let next = null;
        if (event.key === "ArrowRight" || event.key === "ArrowUp") next = Math.min(5, current + 1);
        if (event.key === "ArrowLeft" || event.key === "ArrowDown") next = Math.max(1, current - 1);
        if (next) { event.preventDefault(); choose(next); buttons[next - 1].focus(); }
      });
      buttons.push(button);
      picker.append(button);
    }
    picker.addEventListener("mouseleave", () => {
      const value = Number(select.value) || 0;
      paint(value);
      caption.textContent = value ? RATING_WORDS[value] : "Поставьте оценку";
    });

    const label = el("span", "field-label", "Оценка *");
    const row = el("div", "star-picker__row");
    row.append(picker, caption);
    field.classList.add("is-enhanced");
    field.prepend(label, row);
    choose(Number(select.value) || 0);
  }

  /* ---------- Ошибки под полями ---------- */
  function clearErrors() {
    form.querySelectorAll(".is-invalid").forEach((node) => node.classList.remove("is-invalid"));
    form.querySelectorAll("[data-error-for]").forEach((node) => { node.textContent = ""; });
  }

  function showErrors(fields) {
    Object.entries(fields).forEach(([rawName, value]) => {
      const name = rawName === "non_field_errors" ? "__all__" : rawName;
      const text = Array.isArray(value) ? value.join(" ") : String(value);
      const slot = form.querySelector(`[data-error-for="${CSS.escape(name)}"]`);
      const input = form.querySelector(`[name="${CSS.escape(name)}"]`);
      if (input) input.classList.add("is-invalid");
      if (slot) slot.textContent = text;
      else window.Toasts.show("danger", text);
    });
  }

  /* ---------- Построение новой рецензии ---------- */
  function likeButton(review) {
    const button = el("button", "like-btn");
    button.type = "button";
    button.disabled = true; // свою рецензию отмечать нельзя
    button.title = "Нельзя отмечать собственную рецензию";
    button.setAttribute("aria-label", `Полезно: ${review.likes_count}`);
    button.append(el("span", "", "Полезно 👍"), el("span", "like-btn__count", String(review.likes_count)));
    return button;
  }

  function reviewNode(review) {
    const article = el("article", "review is-new");
    article.dataset.reviewId = String(review.id);
    const avatar = el("span", "avatar", (review.user || "?").slice(0, 1).toUpperCase());
    avatar.setAttribute("aria-hidden", "true");

    const head = el("div", "review__head");
    const date = new Date(review.created_at);
    const dateText = Number.isNaN(date.getTime()) ? "" : date.toLocaleDateString("ru-RU", { day: "2-digit", month: "long", year: "numeric" }).replace(/\s?г\.$/, "");
    head.append(el("span", "review__user", review.user), starsNode(review.rating), el("span", "review__date", dateText));

    const text = el("p", "review__text");
    String(review.text).split("\n").forEach((line, index) => {
      if (index > 0) text.append(document.createElement("br"));
      text.append(document.createTextNode(line));
    });

    const links = el("div", "review__links");
    const edit = el("a", "link-soft", "Изменить");
    edit.href = form.dataset.editUrl.replace("/0/", `/${Number(review.id)}/`);
    const remove = el("a", "link-danger", "Удалить");
    remove.href = form.dataset.deleteUrl.replace("/0/", `/${Number(review.id)}/`);
    links.append(edit, remove);

    const foot = el("div", "review__foot");
    foot.append(likeButton(review), links);
    const body = el("div", "review__body");
    body.append(head, text, foot);
    article.append(avatar, body);
    return article;
  }

  function replaceFormWithNotice(review) {
    const notice = el("div", "notice");
    const info = el("div");
    info.append(el("h3", "notice__title", "Ваш отзыв опубликован"), el("p", "notice__text", "Вы уже оценили эту книгу. Отзыв можно изменить или удалить."));
    const actions = el("div", "notice__actions");
    const edit = el("a", "btn btn-soft btn-sm", "Изменить");
    edit.href = form.dataset.editUrl.replace("/0/", `/${Number(review.id)}/`);
    const remove = el("a", "btn btn-soft btn-soft--danger btn-sm", "Удалить");
    remove.href = form.dataset.deleteUrl.replace("/0/", `/${Number(review.id)}/`);
    actions.append(edit, remove);
    notice.append(info, actions);
    form.replaceWith(notice);
  }

  /** Пересчитывает средний рейтинг в блоке отзывов и в шапке страницы. */
  function updateSummary(rating) {
    if (!section) return;
    const count = (Number(section.dataset.count) || 0) + 1;
    const sum = (Number(section.dataset.sum) || 0) + rating;
    section.dataset.count = String(count);
    section.dataset.sum = String(sum);
    const average = sum / count;
    const averageText = average.toFixed(1).replace(".", ",");

    const summary = section.querySelector("[data-rating-summary]");
    if (summary) {
      summary.hidden = false;
      summary.replaceChildren(starsNode(average), document.createTextNode(" "), el("strong", "", averageText), document.createTextNode(" "), el("span", "text-muted-ui", `из 5, отзывов: ${count}`));
    }
    const chip = document.querySelector("[data-hero-rating]");
    if (chip) chip.replaceChildren(starsNode(average), document.createTextNode(" "), el("strong", "", averageText), document.createTextNode(` · отзывов: ${count}`));
  }

  /* ---------- Отправка ---------- */
  function setBusy(button, busy) {
    if (!button) return;
    if (busy) {
      button.dataset.label = button.textContent;
      button.disabled = true;
      const spinner = el("span", "spinner-border spinner-border-sm me-2");
      spinner.setAttribute("aria-hidden", "true");
      button.replaceChildren(spinner, document.createTextNode("Отправка"));
    } else {
      button.disabled = false;
      if (button.dataset.label) button.textContent = button.dataset.label;
    }
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (form.dataset.busy) return;
    clearErrors();

    const rating = Number(form.elements.rating.value);
    const text = form.elements.text.value.trim();
    const problems = {};
    if (!rating) problems.rating = "Поставьте оценку от 1 до 5.";
    if (text.length < MIN_TEXT) problems.text = text ? `Отзыв слишком короткий: напишите хотя бы ${MIN_TEXT} символов.` : "Напишите текст отзыва.";
    if (text.length > MAX_TEXT) problems.text = `Отзыв слишком длинный: не более ${MAX_TEXT} символов.`;
    if (Object.keys(problems).length > 0) { showErrors(problems); return; }

    form.dataset.busy = "1";
    const button = form.querySelector("[type=submit]");
    setBusy(button, true);
    const result = await window.App.api(form.dataset.endpoint, {
      method: "POST",
      body: { book: Number(form.elements.book.value), rating, text },
    });
    delete form.dataset.busy;
    setBusy(button, false);

    if (!result.ok) {
      const fields = result.data && result.data.error && result.data.error.fields;
      if (fields && Object.keys(fields).length > 0) showErrors(fields);
      else window.Toasts.show(result.status === 401 ? "warning" : "danger", window.App.errorText(result));
      return;
    }

    const list = section && section.querySelector(".review-list");
    if (list) {
      const empty = list.querySelector(".hint-row");
      if (empty) empty.remove();
      const node = reviewNode(result.data);
      list.prepend(node);
      node.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "nearest" });
    }
    updateSummary(rating);
    replaceFormWithNotice(result.data);
    window.Toasts.show("success", form.dataset.flash || "Спасибо! Ваш отзыв опубликован.");
    document.dispatchEvent(new CustomEvent("review:added", { detail: { id: result.data.id, rating } }));
  });

  setupStars();
})();
