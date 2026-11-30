/* ReelVault — envio de várias fotos (3 em paralelo, progresso por arquivo) */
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
        : "Você pode selecionar várias de uma vez";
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
        summary.textContent = "Selecione ao menos uma imagem.";
        return;
      }

      submit.disabled = true;
      progressBox.classList.remove("is-hidden");
      const folder = form.querySelector('[name="folder"]').value;
      const totalBytes = files.reduce((acc, f) => acc + f.size, 0) || 1;
      const loaded = new Array(files.length).fill(0);
      const items = Array.from(list.children);
      let done = 0, failed = 0, cursor = 0;

      const refresh = () => {
        const pct = Math.round(loaded.reduce((a, b) => a + b, 0) / totalBytes * 100);
        bar.style.width = pct + "%";
        label.textContent = `${done + failed}/${files.length} · ${pct}%`;
      };

      async function worker() {
        while (cursor < files.length) {
          const index = cursor++;
          const item = items[index];
          item?.classList.add("is-uploading");
          const ok = await sendOne(files[index], folder, (bytes) => { loaded[index] = bytes; refresh(); });
          loaded[index] = files[index].size;
          ok ? done++ : failed++;
          item?.classList.remove("is-uploading");
          item?.classList.add(ok ? "is-done" : "is-error");
          refresh();
        }
      }

      await Promise.all(Array.from({ length: Math.min(CONCURRENCY, files.length) }, worker));

      if (done) {
        const params = new URLSearchParams({ tipo: "fotos" });
        window.location.href = (folder ? `/pastas/${folder}/` : "/pastas/") + "?" + params;
      } else {
        submit.disabled = false;
        label.textContent = `Nenhuma imagem enviada (${failed} com erro). Verifique o formato.`;
      }
    });

    function sendOne(file, folder, onProgress) {
      return new Promise((resolve) => {
        const data = new FormData();
        data.append("files", file);
        data.append("folder", folder);
        const xhr = new XMLHttpRequest();
        xhr.open("POST", form.action || window.location.pathname);
        xhr.setRequestHeader("X-Requested-With", "XMLHttpRequest");
        xhr.setRequestHeader("X-CSRFToken", window.ReelVault.csrfToken());
        xhr.upload.addEventListener("progress", (ev) => ev.lengthComputable && onProgress(ev.loaded));
        xhr.addEventListener("load", () => resolve(xhr.status === 200));
        xhr.addEventListener("error", () => resolve(false));
        xhr.send(data);
      });
    }
  });

  function formatSize(bytes) {
    const units = ["B", "KB", "MB", "GB"];
    let i = 0;
    while (bytes >= 1024 && i < units.length - 1) { bytes /= 1024; i++; }
    return bytes.toFixed(i ? 1 : 0) + " " + units[i];
  }
})();
