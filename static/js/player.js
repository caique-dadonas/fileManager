/* ReelVault — player: retomar, salvar progresso, favoritos e capa */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", () => {
    const video = document.querySelector("[data-player]");
    if (!video) return;

    const progressUrl = video.dataset.progressUrl;
    const resume = parseFloat(video.dataset.resume) || 0;
    let lastSaved = 0;

    // Retoma de onde parou
    video.addEventListener("loadedmetadata", () => {
      if (resume > 5 && resume < video.duration - 5) video.currentTime = resume;
    }, { once: true });

    function saveProgress(force) {
      if (!video.duration || isNaN(video.duration)) return;
      const now = Date.now();
      if (!force && now - lastSaved < 5000) return;
      lastSaved = now;

      const data = new FormData();
      data.append("position", video.currentTime.toFixed(2));
      data.append("duration", video.duration.toFixed(2));
      data.append("csrfmiddlewaretoken", window.ReelVault.csrfToken());

      if (force && navigator.sendBeacon) {
        navigator.sendBeacon(progressUrl, data);
      } else {
        window.ReelVault.post(progressUrl, data).catch(() => {});
      }
    }

    video.addEventListener("timeupdate", () => saveProgress(false));
    video.addEventListener("pause", () => saveProgress(true));
    video.addEventListener("ended", () => saveProgress(true));
    window.addEventListener("pagehide", () => saveProgress(true));

    // Atalhos de teclado
    document.addEventListener("keydown", (e) => {
      if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) return;
      if (e.key === " " || e.key === "k") { e.preventDefault(); video.paused ? video.play() : video.pause(); }
      if (e.key === "ArrowRight") video.currentTime += 10;
      if (e.key === "ArrowLeft") video.currentTime -= 10;
      if (e.key === "f") document.fullscreenElement ? document.exitFullscreen() : video.requestFullscreen();
    });

    // Favoritar
    const favBtn = document.querySelector("[data-favorite]");
    favBtn?.addEventListener("click", async () => {
      const res = await window.ReelVault.post(favBtn.dataset.url);
      if (res.ok) {
        const json = await res.json();
        favBtn.classList.toggle("is-favorite", json.favorite);
      }
    });

    // Capa: frame atual ou aleatória
    const preview = document.querySelector("[data-cover-preview]");
    const info = document.querySelector("[data-cover-info]");

    document.querySelectorAll("[data-cover-action]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const payload = {};
        if (btn.hasAttribute("data-use-current")) payload.second = video.currentTime.toFixed(2);

        btn.disabled = true;
        try {
          const res = await window.ReelVault.post(btn.dataset.url, payload);
          const json = await res.json();
          if (json.ok) {
            preview.src = json.cover_url;
            video.poster = json.cover_url;
            info.textContent = "Frame em " + formatTime(json.second);
          } else {
            info.textContent = "Não foi possível gerar a capa";
          }
        } finally {
          btn.disabled = false;
        }
      });
    });
  });

  function formatTime(total) {
    total = Math.floor(total || 0);
    const h = Math.floor(total / 3600);
    const m = Math.floor((total % 3600) / 60);
    const s = total % 60;
    const pad = (n) => String(n).padStart(2, "0");
    return h ? `${pad(h)}:${pad(m)}:${pad(s)}` : `${pad(m)}:${pad(s)}`;
  }
})();
