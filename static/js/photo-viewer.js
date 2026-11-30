/* ReelVault — visualizador de fotos: teclado, swipe, zoom e painel de informações */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", () => {
    const viewer = document.querySelector("[data-viewer]");
    if (!viewer) return;

    const { prev, next, back, pending } = viewer.dataset;
    const stage = viewer.querySelector("[data-viewer-stage]");
    const img = viewer.querySelector("[data-viewer-img]");
    const go = (url) => { if (url) window.location.replace(url); };

    // Painel de informações (lembra a preferência)
    const toggleInfo = () => {
      const open = viewer.classList.toggle("is-info-open");
      localStorage.setItem("rv-info", open ? "1" : "0");
    };
    if (localStorage.getItem("rv-info") === "1") viewer.classList.add("is-info-open");
    viewer.querySelector("[data-info-toggle]")?.addEventListener("click", toggleInfo);

    // Teclado
    document.addEventListener("keydown", (e) => {
      if (["INPUT", "TEXTAREA"].includes(document.activeElement.tagName)) return;
      if (e.key === "ArrowLeft") go(prev);
      else if (e.key === "ArrowRight") go(next);
      else if (e.key === "Escape") window.location.href = back;
      else if (e.key === "i") toggleInfo();
    });

    // Swipe no celular (ignorado com zoom ativo)
    let startX = 0, startY = 0, startT = 0;
    stage.addEventListener("touchstart", (e) => {
      if (e.touches.length !== 1) return;
      startX = e.touches[0].clientX; startY = e.touches[0].clientY; startT = Date.now();
    }, { passive: true });
    stage.addEventListener("touchend", (e) => {
      if (viewer.classList.contains("is-zoomed") || !startT) return;
      const dx = e.changedTouches[0].clientX - startX;
      const dy = e.changedTouches[0].clientY - startY;
      startT = 0;
      if (Math.abs(dx) > 60 && Math.abs(dx) > Math.abs(dy) * 1.5) go(dx > 0 ? prev : next);
      else if (dy > 120 && Math.abs(dy) > Math.abs(dx) * 1.5) window.location.href = back;
    });

    // Zoom 100% com clique / toque duplo
    if (img) {
      img.addEventListener("dblclick", zoom);
      img.addEventListener("click", (e) => { if (window.matchMedia("(hover: hover)").matches) zoom(e); });
    }
    function zoom(e) {
      const zoomed = viewer.classList.toggle("is-zoomed");
      if (zoomed && img.naturalWidth) {
        const rect = img.getBoundingClientRect();
        const rx = (e.clientX - rect.left) / rect.width;
        const ry = (e.clientY - rect.top) / rect.height;
        requestAnimationFrame(() => {
          stage.scrollLeft = img.offsetWidth * rx - stage.clientWidth / 2;
          stage.scrollTop = img.offsetHeight * ry - stage.clientHeight / 2;
        });
      }
    }

    // Foto ainda processando: recarrega quando ficar pronta
    if (pending) {
      const poll = async () => {
        try {
          const json = await (await fetch(pending, { credentials: "same-origin" })).json();
          if (json.photos[0] && json.photos[0].status !== "pending") return window.location.reload();
        } catch (_) { /* tenta de novo */ }
        setTimeout(poll, 2000);
      };
      setTimeout(poll, 1500);
    }
  });
})();
