/* The Library page: filtering by name, suggesting people, and selecting titles
   to delete. The delete dialog arrives later, so it is found when it is used. */
(function () {
  "use strict";
  const list = document.getElementById("library-list");
  const people = document.getElementById("library-people");
  const MEGABYTE = 1024 * 1024;
  const GIGABYTE = 1024 * MEGABYTE;

  function size(bytes) {
    return bytes >= GIGABYTE ? (bytes / GIGABYTE).toFixed(2) + " GB" : Math.round(bytes / MEGABYTE) + " MB";
  }

  // --- people ---

  if (people) {
    const names = JSON.parse(document.getElementById("library-people-names").textContent);
    const found = document.getElementById("library-people-found");
    const MOST = 8;
    // An accent does not have to be typed.
    function plain(text) { return text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase(); }
    people.addEventListener("input", function () {
      const wanted = plain(people.value.trim());
      const hits = wanted ? names.filter(function (name) { return plain(name).includes(wanted); }) : [];
      found.replaceChildren.apply(found, hits.slice(0, MOST).map(function (name) {
        const button = document.createElement("button");
        button.name = "person";
        button.value = name;
        button.textContent = name;
        return button;
      }));
      if (wanted && !hits.length) { found.textContent = "Nobody with that name in the library."; }
    });
    // Enter picks the first name instead of sending the half-typed one nowhere.
    people.addEventListener("keydown", function (event) {
      if (event.key !== "Enter" || !people.value.trim()) { return; }
      event.preventDefault();
      const first = found.querySelector("button");
      if (first) { first.click(); }
    });
  }

  // Coming back, the browser may refill the form with choices the list does not show.
  addEventListener("pageshow", function () {
    document.querySelectorAll(".library-filters form").forEach(function (form) { form.reset(); });
    document.querySelectorAll(".library-sort option").forEach(function (option) { option.selected = option.defaultSelected; });
  });

  if (!list) { return; }

  // --- by name, and the counts ---

  const nameBox = document.querySelector(".library-filter");
  const bar = document.getElementById("library-bulk");
  // Only an admin can select and delete.
  const most = bar ? Number(bar.dataset.most) : 0;

  function rows() { return Array.from(list.querySelectorAll(".library-row")); }
  function shownRows() { return rows().filter(function (row) { return !row.hidden; }); }
  function tick(row) { return row.querySelector(".library-tick"); }
  function total(some) { return some.reduce(function (sum, row) { return sum + Number(row.dataset.size); }, 0); }
  function chosen() { return !bar ? [] : rows().filter(function (row) { return tick(row).checked; }); }

  function count() {
    const shown = shownRows();
    document.getElementById("library-count").textContent =
      shown.length + (shown.length === 1 ? " title, " : " titles, ") + size(total(shown));
    document.getElementById("library-none").hidden = shown.length > 0;
    if (!bar) { return; }
    const picked = chosen();
    document.getElementById("library-selected").textContent =
      picked.length + " selected, " + size(total(picked)) + (picked.length > most ? ". At most " + most + " at a time." : "");
    bar.querySelector(".danger").disabled =
      !picked.length || picked.length > most || bar.classList.contains("htmx-request");
  }

  function filterByName() {
    const wanted = nameBox.value.trim().toLowerCase();
    rows().forEach(function (row) {
      row.hidden = !row.dataset.name.includes(wanted);
      // What cannot be seen is never deleted.
      if (bar && row.hidden) { tick(row).checked = false; }
    });
    count();
  }
  nameBox.addEventListener("input", filterByName);
  // The browser may refill the box, and the ticks, when coming back to the page.
  addEventListener("pageshow", function () { if (bar) { selecting(false); } filterByName(); });
  document.addEventListener("htmx:afterSettle", filterByName);

  if (!bar) { filterByName(); return; }

  // --- selecting ---

  const selectButton = document.getElementById("library-select");

  function selecting(on) {
    list.classList.toggle("select-mode", on);
    selectButton.setAttribute("aria-pressed", String(on));
    rows().forEach(function (row) {
      tick(row).checked = false;
      if (on) { row.open = false; }
    });
    count();
  }
  function isSelecting() { return list.classList.contains("select-mode"); }

  selectButton.addEventListener("click", function () { selecting(!isSelecting()); });
  document.getElementById("library-cancel").addEventListener("click", function () {
    selecting(false);
    selectButton.focus();
  });
  document.getElementById("library-all").addEventListener("click", function () {
    shownRows().forEach(function (row, at) { tick(row).checked = at < most; });
    count();
  });
  list.addEventListener("click", function (event) {
    if (!isSelecting() || event.target.matches(".library-tick")) { return; }
    const summary = event.target.closest(".library-row > summary");
    if (!summary) { return; }
    // The whole row ticks instead of opening.
    event.preventDefault();
    const box = tick(summary.parentElement);
    box.checked = !box.checked;
    count();
  });
  list.addEventListener("change", count);

  // --- deleting, one title after another ---

  const TOO_MANY_REQUESTS = 429;
  const PAUSE_MS = 5000;

  async function deleteOne(url, entry, stopAdding) {
    const form = new URLSearchParams({ item_id: entry.dataset.itemId, fingerprint: entry.dataset.fingerprint });
    if (stopAdding && entry.dataset.following) { form.set("stop_following", "true"); }
    const response = await fetch(url, { method: "POST", body: form, headers: { Accept: "application/json" } });
    // A redirect is the login page.
    if (response.redirected) { return { isSignedOut: true }; }
    if (response.status === TOO_MANY_REQUESTS) { return { isTooFast: true }; }
    const result = await response.json();
    if (!result.error && typeof result.bytes_freed !== "number") { throw new Error("no answer"); }
    return result;
  }

  function line(entry, text) {
    const item = document.createElement("li");
    item.textContent = entry.dataset.title + ": " + text;
    return item;
  }

  window.deleteSelected = async function (form) {
    const dialog = form.closest("dialog");
    const entries = Array.from(dialog.querySelectorAll("[data-fingerprint]"));
    const stopAdding = Boolean(form.elements.stop_following && form.elements.stop_following.checked);
    const progress = dialog.querySelector(".bulk-progress");
    const status = progress.querySelector("[role=status]");
    const failures = progress.querySelector("ul");
    const stop = progress.querySelector("button");
    let isStopped = false, isRunning = true, deleted = 0, freed = 0, problem = "";
    dialog.querySelector(".bulk-question").hidden = true;
    progress.hidden = false;
    const heading = dialog.querySelector("h2");
    heading.textContent = "Deleting";
    stop.focus();
    stop.onclick = function () {
      if (!isRunning) { dialog.close(); return; }
      isStopped = true;
      stop.disabled = true;
      stop.textContent = "Stopping after this one";
    };
    dialog.addEventListener("cancel", function (event) {
      if (isRunning) { event.preventDefault(); stop.click(); }
    });
    // Coming back to a page the browser kept must not go on deleting.
    addEventListener("pagehide", function () { isStopped = true; });
    for (let at = 0; at < entries.length && !isStopped; at += 1) {
      const entry = entries[at];
      status.textContent = "Deleting " + (at + 1) + " of " + entries.length + ": " + entry.dataset.title;
      try {
        const result = await deleteOne(form.dataset.url, entry, stopAdding);
        if (result.isSignedOut) {
          problem = " You are signed out, so the rest was not deleted. Reload the page to sign in.";
          break;
        }
        if (result.isTooFast) {
          status.textContent = "Waiting a moment before " + entry.dataset.title;
          await new Promise(function (done) { setTimeout(done, PAUSE_MS); });
          at -= 1;
          continue;
        }
        if (result.error) { failures.append(line(entry, result.error)); continue; }
        deleted += 1;
        freed += result.bytes_freed;
        const row = document.getElementById(entry.dataset.rowId);
        if (row) { row.remove(); }
      } catch (error) {
        // Nobody can say whether this one went, so nothing more is tried.
        problem = " medialab did not answer at " + entry.dataset.title + ". Reload the page to see what is left.";
        break;
      }
    }
    isRunning = false;
    heading.textContent = deleted < entries.length ? "Not everything was deleted" : "Deleted";
    status.textContent = deleted + " of " + entries.length + " deleted, " + size(freed) + " freed." + problem;
    progress.querySelector(".bulk-kept").hidden = !failures.children.length;
    stop.disabled = false;
    stop.textContent = "Close";
    // A second Escape closes it whatever the page says.
    if (!dialog.open) { dialog.showModal(); }
    stop.focus();
    selecting(false);
    filterByName();
  };
})();
