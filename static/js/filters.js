/* Каталог: фильтры применяются сразу при выборе значения (кнопка «Применить» остаётся для работы без JavaScript). */
(() => {
  "use strict";
  const form = document.querySelector("form[data-auto-submit]");
  if (!form) return;
  form.querySelectorAll("select").forEach((select) => {
    select.addEventListener("change", () => form.requestSubmit());
  });
})();
