/* ReelVault — acompanha a conversão do vídeo e recarrega quando terminar */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", () => {
    const box = document.querySelector("[data-convert]");
    if (!box || box.dataset.status === "failed") return;

    const label = box.querySelector("[data-convert-label]");
    const bar = box.querySelector("[data-convert-bar]");
    const pct = box.querySelector("[data-convert-pct]");

    async function poll() {
      try {
        const res = await fetch(box.dataset.url, { credentials: "same-origin" });
        const json = await res.json();
        if (json.status === "ready" || json.status === "failed") {
          window.location.reload();
          return;
        }
        label.textContent = json.label;
        bar.style.width = json.progress + "%";
        pct.textContent = json.progress + "%";
      } catch (_) { /* tenta de novo no próximo ciclo */ }
      setTimeout(poll, 3000);
    }

    setTimeout(poll, 3000);
  });
})();
