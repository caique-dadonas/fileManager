/* ReelVault — envio em lote: fotos, vídeos e ZIP (3 em paralelo, progresso por arquivo) */
(function () {
  "use strict";

  const CONCURRENCY = 3;

  document.addEventListener("DOMContentLoaded", () => {
    const form = document.querySelector("[data-photo-upload]");
    if (!form) return;

    const input = form.querySelector("[data-photo-input]");
    const dropzone = form.querySelector("[data-dropzone]");
    const summary = form.querySelector("[data-photo-summary]");
    const list = form.querySelector("[data-upload-list]");
    const progressBox = form.querySelector("[data-upload-progress]");
    const bar = form.querySelector("[data-upload-bar]");
    const label = form.querySelector("[data-upload-label]");
    const submit = form.querySelector("[data-upload-submit]");
    let files = [];

    function setFiles(fileList) {
      files = Array.from(fileList);
      const total = files.reduce((acc, f) => acc + f.size, 0);
      summary.textContent = files.length
        ? `${files.length} arquivo(s) selecionado(s) · ${formatSize(total)}`
        : "Fotos, vídeos e ZIP · vários de uma vez";
      list.replaceChildren(...files.slice(0, 200).map((f) => {
        const li = document.createElement("li");
        li.textContent = f.name;
        return li;
      }));
    }

    input.addEventListener("change", () => setFiles(input.files));

    ["dragenter", "dragover"].forEach((ev) => dropzone.addEventListener(ev, (e) => {
      e.preventDefault();
      dropzone.classList.add("is-over");
    }));
    ["dragleave", "drop"].forEach((ev) => dropzone.addEventListener(ev, (e) => {
      e.preventDefault();
      dropzone.classList.remove("is-over");
    }));
    dropzone.addEventListener("drop", (e) => setFiles(e.dataTransfer.files));

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!files.length) {
        summary.textContent = "Selecione ao menos um arquivo.";
        return;
      }

      submit.disabled = true;
      progressBox.classList.remove("is-hidden");
      const folder = form.querySelector('[name="folder"]').value;
      const separate = form.querySelector('[name="separate"]')?.checked || false;
      const totalBytes = files.reduce((acc, f) => acc + f.size, 0) || 1;
      const loaded = new Array(files.length).fill(0);
      const items = Array.from(list.children);
      const totals = { photos: 0, videos: 0, queued: 0, skipped: 0 };
      const errors = [];
      let finished = 0, cursor = 0;

      const refresh = () => {
        const pct = Math.round(loaded.reduce((a, b) => a + b, 0) / totalBytes * 100);
        bar.style.width = pct + "%";
        label.textContent = pct >= 100 && finished < files.length
          ? `${finished}/${files.length} · processando (ZIPs grandes levam alguns instantes)...`
          : `${finished}/${files.length} · ${pct}%`;
      };

      async function worker() {
        while (cursor < files.length) {
          const index = cursor++;
          const file = files[index];
          const item = items[index];
          item?.classList.add("is-uploading");
          const result = await sendOne(file, folder, separate, (bytes) => { loaded[index] = bytes; refresh(); });
          loaded[index] = file.size;
          finished++;
          Object.keys(totals).forEach((k) => { totals[k] += result[k] || 0; });
          (result.errors || []).forEach((msg) => errors.push(msg));
          item?.classList.remove("is-uploading");
          item?.classList.add(result.ok ? "is-done" : "is-error");
          if (item && /\.zip$/i.test(file.name)) {
            item.textContent = result.ok
              ? `${file.name} — ${describe(result)}`
              : `${file.name} — ${(result.errors || ["erro"]).join(" ")}`;
          }
          refresh();
        }
      }

      await Promise.all(Array.from({ length: Math.min(CONCURRENCY, files.length) }, worker));

      const dest = (folder ? `/pastas/${folder}/` : "/pastas/");
      if (!errors.length && (totals.photos || totals.videos)) {
        window.location.href = dest;
        return;
      }
      // Algo falhou: mostra o resumo e deixa o usuário ver os erros antes de sair
      submit.disabled = false;
      label.textContent = (totals.photos || totals.videos)
        ? `Enviado: ${describe(totals)}. ${errors.length} erro(s).`
        : `Nada foi enviado (${errors.length} erro(s)). Verifique o formato.`;
      if (totals.photos || totals.videos) {
        const cancel = form.querySelector("[data-upload-cancel]");
        if (cancel) { cancel.href = dest; cancel.textContent = "Abrir pasta"; }
      }
      errors.forEach((msg) => {
        const li = document.createElement("li");
        li.className = "is-error";
        li.textContent = msg;
        list.appendChild(li);
      });
    });

    function sendOne(file, folder, separate, onProgress) {
      return new Promise((resolve) => {
        const data = new FormData();
        data.append("files", file);
        data.append("folder", folder);
        if (separate) data.append("separate", "on");
        const xhr = new XMLHttpRequest();
        xhr.open("POST", form.action || window.location.pathname);
        xhr.setRequestHeader("X-Requested-With", "XMLHttpRequest");
        xhr.setRequestHeader("X-CSRFToken", window.ReelVault.csrfToken());
        xhr.upload.addEventListener("progress", (ev) => ev.lengthComputable && onProgress(ev.loaded));
        xhr.addEventListener("load", () => {
          let json = {};
          try { json = JSON.parse(xhr.responseText); } catch (_) { /* resposta não-JSON */ }
          if (!json.errors && xhr.status !== 200) json.errors = [`${file.name}: erro ${xhr.status}`];
          resolve({ ok: xhr.status === 200 && json.ok, ...json });
        });
        xhr.addEventListener("error", () => resolve({ ok: false, errors: [`${file.name}: falha de conexão`] }));
        xhr.send(data);
      });
    }

    function describe(t) {
      const parts = [];
      if (t.photos) parts.push(`${t.photos} foto(s)`);
      if (t.videos) parts.push(`${t.videos} vídeo(s)`);
      if (t.skipped) parts.push(`${t.skipped} ignorado(s)`);
      return parts.join(", ") || "nada importado";
    }
  });

  function formatSize(bytes) {
    const units = ["B", "KB", "MB", "GB"];
    let i = 0;
    while (bytes >= 1024 && i < units.length - 1) { bytes /= 1024; i++; }
    return bytes.toFixed(i ? 1 : 0) + " " + units[i];
  }
})();
