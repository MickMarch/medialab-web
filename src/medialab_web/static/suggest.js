/* Names under the search box while someone types. It only ever helps: a slow or
   failed answer shows nothing, and the search works without it. */
(function () {
  "use strict";
  const form = document.querySelector("form[data-suggest-path]");
  if (!form) { return; }
  const input = form.elements.query;
  const list = document.getElementById(input.getAttribute("aria-controls"));
  const pauseMs = Number(form.dataset.suggestPauseMs);
  const minLength = Number(form.dataset.suggestMinLength);
  let timer = 0;
  let request = null;

  function stop() {
    clearTimeout(timer);
    if (request) { request.abort(); }
    request = null;
  }

  function options() { return Array.from(list.querySelectorAll("[role=option]")); }

  function mark(option) {
    options().forEach(function (each) { each.setAttribute("aria-selected", String(each === option)); });
    if (option) {
      input.setAttribute("aria-activedescendant", option.id);
      option.scrollIntoView({ block: "nearest" });
    } else {
      input.removeAttribute("aria-activedescendant");
    }
  }

  function show(html) {
    list.innerHTML = html;
    list.hidden = options().length === 0;
    input.setAttribute("aria-expanded", String(!list.hidden));
    mark(null);
  }

  function close() {
    stop();
    show("");
  }

  async function ask() {
    const mine = new AbortController();
    request = mine;
    let html = "";
    try {
      const url = form.dataset.suggestPath + "?" + new URLSearchParams(new FormData(form));
      const response = await fetch(url, { signal: mine.signal });
      // A redirect is the login page, not a list.
      if (response.ok && !response.redirected) { html = await response.text(); }
    } catch (error) {
      html = "";
    }
    if (request === mine) { show(html); }
  }

  input.addEventListener("input", function () {
    stop();
    mark(null);
    if (input.value.trim().length < minLength) { close(); return; }
    timer = setTimeout(ask, pauseMs);
  });

  input.addEventListener("keydown", function (event) {
    if (event.isComposing) { return; }
    if (event.key === "Escape") {
      if (!list.hidden) { event.preventDefault(); }
      close();
      return;
    }
    if (list.hidden) { return; }
    const all = options();
    const at = all.findIndex(function (each) { return each.id === input.getAttribute("aria-activedescendant"); });
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      stop();  // a later answer would replace the name being picked
      // One place more than there are names: none, back in the text.
      const places = all.length + 1;
      const step = event.key === "ArrowDown" ? 1 : -1;
      mark(all[(at + 1 + step + places) % places - 1] || null);
    } else if (event.key === "Enter" && at >= 0) {
      event.preventDefault();
      all[at].click();
    }
  });

  list.addEventListener("pointerdown", stop);
  // Keeps the text box focused while a name is pressed, so the press arrives.
  list.addEventListener("mousedown", function (event) { event.preventDefault(); });
  input.addEventListener("blur", close);
  form.addEventListener("submit", close);
  form.addEventListener("change", close);
  window.addEventListener("pagehide", close);
})();
