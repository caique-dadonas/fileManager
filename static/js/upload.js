/* ReelVault — envio de vídeo com barra de progresso e escolha da capa */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", () => {
    const form = document.querySelector("[data-upload-form]");
    if (!form) return;

    // Mostra apenas o campo da capa correspondente ao modo escolhido
    const modeInputs = form.querySelectorAll('input[name="cover_mode"]');
    const coverFields = form.querySelectorAll("[data-cover-field]");

    function syncCoverFields() {
      const mode = form.querySelector('input[name="cover_mode"]:checked')?.value;
      coverFields.forEach((field) => field.classList.toggle("is-hidden", field.dataset.coverField !== mode));
    }
    modeInputs.forEach((input) => input.addEventListener("change", syncCoverFields));
    syncCoverFields();

    // Um vídeo: preenche o título com o nome do arquivo. Vários: cada um usa o próprio nome.
    const fileInput = form.querySelector('input[name="file"]');
    const titleInput = form.querySelector('input[name="title"]');
    const list = form.querySelector("[data-upload-list]");
    const titleField = titleInput?.closest(".field");
    let autoTitle = "";

    fileInput?.addEventListener("change", () => {
      const files = Array.from(fileInput.files);
      const many = files.length > 1;
      titleField?.classList.toggle("is-hidden", many);
      if (titleInput && (!titleInput.value || titleInput.value === autoTitle)) {
        autoTitle = files.length === 1 ? files[0].name.replace(/\.[^.]+$/, "").replace(/[_.]/g, " ") : "";
        titleInput.value = autoTitle;
      }
      list.replaceChildren(...(many ? files : []).map((f) => {
        const li = document.createElement("li");
        li.textContent = f.name;
        return li;
      }));
    });

    // Envio via XHR (um vídeo por vez) para ter progresso
    const progressBox = form.querySelector("[data-upload-progress]");
    const bar = form.querySelector("[data-upload-bar]");
    const label = form.querySelector("[data-upload-label]");
    const submit = form.querySelector("[data-upload-submit]");
    const errorBox = form.querySelector("[data-upload-error]");

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      errorBox.classList.add("is-hidden");
      form.querySelectorAll(".field__error.js").forEach((el) => el.remove());

      const files = Array.from(fileInput?.files || []);
      if (files.length <= 1) {
        // Um vídeo: comportamento normal (abre o vídeo ao terminar)
        submit.disabled = true;
        const result = await sendOne(new FormData(form), (pct) => {
          bar.style.width = pct + "%";
          label.textContent = pct < 100 ? pct + "%" : "Processando capa...";
        });
        if (result.ok) { window.location.href = result.redirect; return; }
        submit.disabled = false;
        progressBox.classList.add("is-hidden");
        showErrors(result.errors);
        return;
      }

      // Vários vídeos: envia em sequência, com a mesma pasta/capa para todos
      submit.disabled = true;
      fileInput.disabled = true;
      const totalBytes = files.reduce((a, f) => a + f.size, 0) || 1;
      const items = Array.from(list.children);
      let sentBytes = 0, ok = 0;
      const failures = [];

      for (let i = 0; i < files.length; i++) {
        const file = files[i];
        const data = new FormData(form);
        data.set("file", file);
        data.set("title", "");
        data.set("batch", "1");
        items[i]?.classList.add("is-uploading");
        const result = await sendOne(data, (pct, loaded) => {
          const overall = Math.round((sentBytes + loaded) / totalBytes * 100);
          bar.style.width = overall + "%";
          label.textContent = `Vídeo ${i + 1} de ${files.length} · ` + (pct < 100 ? `${pct}%` : "processando capa...");
        });
        sentBytes += file.size;
        items[i]?.classList.remove("is-uploading");
        items[i]?.classList.add(result.ok ? "is-done" : "is-error");
        if (result.ok) {
          ok++;
        } else {
          const msgs = Object.values(result.errors).flat().join(" ");
          failures.push(`${file.name}: ${msgs}`);
          if (items[i]) items[i].textContent = `${file.name} — ${msgs}`;
        }
      }

      const folder = form.querySelector('[name="folder"]')?.value;
      const dest = (folder ? `/pastas/${folder}/` : "/pastas/") + "?tipo=videos";
      if (!failures.length) { window.location.href = dest; return; }

      fileInput.disabled = false;
      submit.disabled = false;
      label.textContent = `${ok} de ${files.length} vídeo(s) enviado(s). ${failures.length} com erro.`;
      if (ok) {
        errorBox.textContent = "Alguns vídeos falharam (veja a lista). Os demais já estão na pasta.";
        errorBox.classList.remove("is-hidden");
      }
    });

    function sendOne(data, onProgress) {
      return new Promise((resolve) => {
        bar.style.width = "0%";
        label.textContent = "0%";
        progressBox.classList.remove("is-hidden");
        const xhr = new XMLHttpRequest();
        xhr.open("POST", form.action || window.location.href);
        xhr.setRequestHeader("X-Requested-With", "XMLHttpRequest");
        xhr.setRequestHeader("X-CSRFToken", window.ReelVault.csrfToken());
        xhr.upload.addEventListener("progress", (ev) => {
          if (ev.lengthComputable) onProgress(Math.round((ev.loaded / ev.total) * 100), ev.loaded);
        });
        xhr.addEventListener("load", () => {
          let json = {};
          try { json = JSON.parse(xhr.responseText); } catch (_) { /* resposta não-JSON */ }
          if (xhr.status === 200 && json.ok) resolve({ ok: true, redirect: json.redirect });
          else resolve({ ok: false, errors: json.errors || { __all__: ["Falha no envio (" + xhr.status + ")."] } });
        });
        xhr.addEventListener("error", () => resolve({ ok: false, errors: { __all__: ["Erro de conexão durante o envio."] } }));
        xhr.send(data);
      });
    }

    function showErrors(errors) {
      Object.entries(errors).forEach(([name, messages]) => {
        const input = form.querySelector(`[name="${name}"]`);
        const field = input?.closest(".field");
        if (!field) {
          errorBox.textContent = messages.join(" ");
          errorBox.classList.remove("is-hidden");
          return;
        }
        field.classList.remove("is-hidden");
        messages.forEach((msg) => {
          const small = document.createElement("small");
          small.className = "field__error js";
          small.textContent = msg;
          field.appendChild(small);
        });
      });
    }
  });
})();
