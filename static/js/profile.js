/* Личный кабинет: вкладки запоминаются в адресе (#tab-read), а смена статуса на полке переносит карточку
   между вкладками без перезагрузки (по событию shelf:changed из shelf.js). */
(() => {
  "use strict";

  const tabs = Array.from(document.querySelectorAll("[data-profile-tab]"));
  if (tabs.length === 0) return;

  function show(hash) {
    const trigger = tabs.find((tab) => tab.dataset.bsTarget === hash);
    if (trigger && window.bootstrap) window.bootstrap.Tab.getOrCreateInstance(trigger).show();
  }

  if (window.location.hash) show(window.location.hash);
  tabs.forEach((tab) => {
    tab.addEventListener("shown.bs.tab", () => history.replaceState(null, "", tab.dataset.bsTarget));
  });

  function refresh() {
    document.querySelectorAll("[data-shelf-grid]").forEach((grid) => {
      const key = grid.dataset.shelfGrid;
      const count = grid.querySelectorAll("[data-shelf-item]").length;
      document.querySelectorAll(`[data-shelf-count="${key}"]`).forEach((badge) => { badge.textContent = count; });
      const empty = document.querySelector(`[data-shelf-empty="${key}"]`);
      if (empty) empty.hidden = count > 0;
    });
  }

  /** Статистика в боковой панели обновляется по API после любого изменения полки. */
  async function refreshStats() {
    const panel = document.querySelector("[data-profile-stats]");
    if (!panel || !panel.dataset.statsUrl) return;
    const result = await window.App.api(panel.dataset.statsUrl);
    if (!result.ok) return;
    const stats = result.data;
    const set = (name, value) => { const node = panel.querySelector(`[data-stat="${name}"]`); if (node) node.textContent = value; };
    set("books_read", stats.books_read);
    set("pages_read", stats.pages_read);
    set("active_books", stats.active_books);
    const genre = panel.querySelector('[data-stat="favorite_genre"]');
    if (genre) genre.textContent = stats.favorite_genre ? stats.favorite_genre.label : "пока нет";
    const gauges = panel.querySelectorAll("[data-gauge]");
    const share = stats.shelf_total ? Math.round((stats.books_read * 100) / stats.shelf_total) : 0;
    window.App.setGauge(gauges[0], share);
    window.App.setGauge(gauges[1], stats.avg_progress);
    const hint = panel.querySelector(".side-card__hint");
    if (hint) hint.textContent = `${stats.shelf_total} на полке`;
  }

  document.addEventListener("shelf:changed", (event) => {
    const { bookId, status } = event.detail;
    const card = document.querySelector(`[data-shelf-item][data-book-id="${bookId}"]`);
    refreshStats();
    if (!card) return;
    const target = status ? document.querySelector(`[data-shelf-grid="${status}"]`) : null;
    if (target) target.prepend(card);
    else card.remove();
    refresh();
  });
})();
