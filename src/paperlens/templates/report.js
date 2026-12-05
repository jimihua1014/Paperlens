/* PaperLens report behaviour: progress bar, sticky nav, legend filters,
   paragraph↔note linkage. No dependencies, no build step. */
(function () {
  "use strict";

  var body = document.body;
  var progress = document.getElementById("progress");
  var nav = document.getElementById("sectionNav");
  var navLinks = Array.prototype.slice.call(
    document.querySelectorAll("#sectionNav a[data-target]")
  );
  var heads = Array.prototype.slice.call(document.querySelectorAll(".section-head"));

  /* ---- reading progress ------------------------------------------------ */
  function onScroll() {
    var h = document.documentElement;
    var max = h.scrollHeight - h.clientHeight;
    var pct = max > 0 ? (h.scrollTop / max) * 100 : 0;
    if (progress) progress.style.width = pct.toFixed(2) + "%";

    if (nav) nav.classList.toggle("is-stuck", h.scrollTop > 8);

    // active section: last heading whose top passed the sticky bar
    var line = 110;
    var current = null;
    heads.forEach(function (head) {
      if (head.getBoundingClientRect().top <= line) current = head;
    });
    navLinks.forEach(function (a) {
      a.classList.toggle(
        "active",
        !!current && a.getAttribute("data-target") === current.id
      );
    });
  }
  window.addEventListener("scroll", onScroll, { passive: true });
  window.addEventListener("resize", onScroll);
  onScroll();

  /* ---- legend filters -------------------------------------------------- */
  var chips = Array.prototype.slice.call(document.querySelectorAll(".chip[data-dim]"));
  chips.forEach(function (chip) {
    chip.addEventListener("click", function () {
      var dim = chip.getAttribute("data-dim");
      var on = chip.getAttribute("aria-pressed") !== "false";
      chip.setAttribute("aria-pressed", on ? "false" : "true");
      body.classList.toggle("dim-off-" + dim, on);
    });
  });

  /* ---- paragraph ↔ note linkage --------------------------------------- */
  var pairs = Array.prototype.slice.call(document.querySelectorAll("[data-pid]"));
  var byPid = {};
  pairs.forEach(function (el) {
    var pid = el.getAttribute("data-pid");
    (byPid[pid] = byPid[pid] || []).push(el);
  });
  pairs.forEach(function (el) {
    el.addEventListener("mouseenter", function () {
      (byPid[el.getAttribute("data-pid")] || []).forEach(function (m) {
        m.classList.add("is-linked");
      });
    });
    el.addEventListener("mouseleave", function () {
      (byPid[el.getAttribute("data-pid")] || []).forEach(function (m) {
        m.classList.remove("is-linked");
      });
    });
  });

  /* ---- keyboard: j/k to move between paragraphs ------------------------ */
  var paras = Array.prototype.slice.call(document.querySelectorAll(".para"));
  var cursor = -1;
  document.addEventListener("keydown", function (ev) {
    if (ev.target && /input|textarea/i.test(ev.target.tagName)) return;
    if (ev.key !== "j" && ev.key !== "k") return;
    cursor += ev.key === "j" ? 1 : -1;
    cursor = Math.max(0, Math.min(paras.length - 1, cursor));
    var target = paras[cursor];
    if (target) target.scrollIntoView({ behavior: "smooth", block: "center" });
  });
})();
