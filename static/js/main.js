/* ReelVault — comportamentos globais */
(function () {
  "use strict";

  // Utilitário compartilhado: token CSRF do cookie
  window.ReelVault = {
    csrfToken() {
      const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
      return match ? decodeURIComponent(match[1]) : "";
    },
    post(url, data) {
      const body = data instanceof FormData ? data : new FormData();
      if (!(data instanceof FormData) && data) {
        Object.entries(data).forEach(([k, v]) => body.append(k, v));
      }
      return fetch(url, {
        method: "POST",
        body,
        credentials: "same-origin",
        headers: { "X-CSRFToken": this.csrfToken(), "X-Requested-With": "XMLHttpRequest" },
      });
    },
  };

  document.addEventListener("DOMContentLoaded", () => {
    // Barras de progresso
    document.querySelectorAll("[data-progress]").forEach((bar) => {
      const value = parseFloat(bar.dataset.progress) || 0;
      bar.style.width = Math.min(Math.max(value, 0), 100) + "%";
    });

    // Voltar / avançar
    document.querySelectorAll("[data-history]").forEach((btn) => {
      btn.addEventListener("click", () => {
        btn.dataset.history === "back" ? history.back() : history.forward();
      });
    });

    // Dropdown do usuário
    document.querySelectorAll("[data-dropdown]").forEach((dropdown) => {
      const toggle = dropdown.querySelector("[data-dropdown-toggle]");
      toggle.addEventListener("click", (e) => {
        e.stopPropagation();
        dropdown.classList.toggle("is-open");
      });
      document.addEventListener("click", (e) => {
        if (!dropdown.contains(e.target)) dropdown.classList.remove("is-open");
      });
    });

    // Toasts somem sozinhos
    document.querySelectorAll(".toast").forEach((toast, i) => {
      setTimeout(() => {
        toast.classList.add("is-leaving");
        setTimeout(() => toast.remove(), 350);
      }, 4000 + i * 400);
    });

    // Linhas horizontais
    document.querySelectorAll("[data-row]").forEach((row) => {
      const track = row.querySelector("[data-row-track]");
      const scroll = (dir) => track.scrollBy({ left: dir * track.clientWidth * 0.9, behavior: "smooth" });
      row.querySelector("[data-row-prev]")?.addEventListener("click", () => scroll(-1));
      row.querySelector("[data-row-next]")?.addEventListener("click", () => scroll(1));
    });

    // Confirmação antes de ações destrutivas
    document.querySelectorAll("form[data-confirm]").forEach((form) => {
      form.addEventListener("submit", (e) => { if (!window.confirm(form.dataset.confirm)) e.preventDefault(); });
    });
    document.querySelectorAll("[data-confirm-toggle]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.preventDefault();
        document.querySelector("[data-confirm-panel]")?.classList.toggle("is-hidden");
      });
    });

    // Favoritar (vídeos e fotos)
    document.querySelectorAll("[data-favorite]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const res = await window.ReelVault.post(btn.dataset.url);
        if (res.ok) btn.classList.toggle("is-favorite", (await res.json()).favorite);
      });
    });

    // Fotos ainda processando: troca o spinner pela miniatura quando ficar pronta
    const pending = document.querySelectorAll("[data-photo-pending]");
    if (pending.length) pollPhotos(pending);

    // Hero com destaques
    const hero = document.querySelector("[data-hero]");
    if (hero) initHero(hero);
  });

  function pollPhotos(nodes) {
    const cards = new Map(Array.from(nodes).map((el) => [el.dataset.photoPending, el]));
    async function tick() {
      try {
        const ids = Array.from(cards.keys()).slice(0, 500).join(",");
        const res = await fetch("/fotos/status/?ids=" + ids, { credentials: "same-origin" });
        const json = await res.json();
        json.photos.forEach((p) => {
          if (p.status === "pending") return;
          const card = cards.get(String(p.id));
          if (!card) return;
          cards.delete(String(p.id));
          card.removeAttribute("data-photo-pending");
          if (p.thumb) {
            const img = document.createElement("img");
            img.src = p.thumb;
            img.alt = card.title;
            card.replaceChildren(img);
          } else {
            card.classList.add("is-failed");
          }
        });
      } catch (_) { /* tenta de novo */ }
      if (cards.size) setTimeout(tick, 2500);
    }
    setTimeout(tick, 2000);
  }

  function initHero(hero) {
    const items = Array.from(hero.querySelectorAll("[data-hero-item]"));
    if (items.length < 2) return;

    const bg = hero.querySelector("[data-hero-bg]");
    const title = hero.querySelector("[data-hero-title]");
    const meta = hero.querySelector("[data-hero-meta]");
    const desc = hero.querySelector("[data-hero-desc]");
    const link = hero.querySelector("[data-hero-link]");
    let current = 0;
    let timer;

    function show(index) {
      const item = items[index];
      current = index;
      items.forEach((el) => el.classList.toggle("is-active", el === item));
      bg.classList.add("is-fading");
      setTimeout(() => {
        bg.src = item.dataset.cover;
        title.textContent = item.dataset.title;
        meta.textContent = item.dataset.meta;
        desc.textContent = item.dataset.desc;
        link.href = item.dataset.url;
        bg.classList.remove("is-fading");
      }, 250);
    }

    function schedule() {
      clearInterval(timer);
      timer = setInterval(() => show((current + 1) % items.length), 8000);
    }

    items.forEach((item, i) => item.addEventListener("click", () => { show(i); schedule(); }));
    schedule();
  }
})();
