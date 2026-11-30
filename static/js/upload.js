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

    // Preenche o título com o nome do arquivo
    const fileInput = form.querySelector('input[name="file"]');
    const titleInput = form.querySelector('input[name="title"]');
    fileInput?.addEventListener("change", () => {
      const file = fileInput.files[0];
      if (file && titleInput && !titleInput.value) {
        titleInput.value = file.name.replace(/\.[^.]+$/, "").replace(/[_.]/g, " ");
      }
    });

    // Envio via XHR para ter progresso
    const progressBox = form.querySelector("[data-upload-progress]");
    const bar = form.querySelector("[data-upload-bar]");
    const label = form.querySelector("[data-upload-label]");
    const submit = form.querySelector("[data-upload-submit]");
    const errorBox = form.querySelector("[data-upload-error]");

    form.addEventListener("submit", (e) => {
      e.preventDefault();
      errorBox.classList.add("is-hidden");
      form.querySelectorAll(".field__error.js").forEach((el) => el.remove());

      const xhr = new XMLHttpRequest();
      xhr.open("POST", form.action || window.location.href);
      xhr.setRequestHeader("X-Requested-With", "XMLHttpRequest");
      xhr.setRequestHeader("X-CSRFToken", window.ReelVault.csrfToken());

      xhr.upload.addEventListener("progress", (ev) => {
        if (!ev.lengthComputable) return;
        const pct = Math.round((ev.loaded / ev.total) * 100);
        bar.style.width = pct + "%";
        label.textContent = pct < 100 ? pct + "%" : "Processando capa...";
      });

      xhr.addEventListener("load", () => {
        let json = {};
        try { json = JSON.parse(xhr.responseText); } catch (_) { /* resposta não-JSON */ }

        if (xhr.status === 200 && json.ok) {
          window.location.href = json.redirect;
          return;
        }
        submit.disabled = false;
        progressBox.classList.add("is-hidden");
        showErrors(json.errors || { __all__: ["Falha no envio (" + xhr.status + ")."] });
      });

      xhr.addEventListener("error", () => {
        submit.disabled = false;
        progressBox.classList.add("is-hidden");
        showErrors({ __all__: ["Erro de conexão durante o envio."] });
      });

      submit.disabled = true;
      bar.style.width = "0%";
      label.textContent = "0%";
      progressBox.classList.remove("is-hidden");
      xhr.send(new FormData(form));
    });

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
