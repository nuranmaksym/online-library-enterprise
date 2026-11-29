/* Кнопка «Полезно 👍» у отзыва: POST /api/reviews/<id>/like/ переключает лайк, счётчик обновляется без перезагрузки. */
(() => {
  "use strict";

  document.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-like-url]");
    if (!button || button.disabled || button.classList.contains("is-busy")) return;

    button.classList.add("is-busy");
    const result = await window.App.api(button.dataset.likeUrl, { method: "POST" });
    button.classList.remove("is-busy");

    if (!result.ok) {
      window.Toasts.show(result.status === 401 ? "warning" : "danger", window.App.errorText(result));
      return;
    }
    const { liked, likes_count: count } = result.data;
    button.setAttribute("aria-pressed", String(liked));
    button.querySelector(".like-btn__count").textContent = count;
    button.setAttribute("aria-label", `Полезно: ${count}${liked ? ", вы отметили эту рецензию" : ""}`);
    button.classList.remove("is-pop");
    void button.offsetWidth; // перезапуск CSS-анимации
    button.classList.add("is-pop");
    window.Toasts.show("success", liked ? "Отмечено как полезное 👍" : "Отметка «Полезно» снята");
  });
})();
