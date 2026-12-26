(function () {
  var PAPER_KEY = "sunlit-paper-variant";
  var isEmbedded = false;

  function applyPaperVariant(variant) {
    var norm = variant === "forest" ? "forest" : "klein";
    if (norm === "forest") {
      document.documentElement.setAttribute("data-paper", "forest");
    } else {
      document.documentElement.removeAttribute("data-paper");
    }
    var btn = document.getElementById("paper-variant-btn");
    if (btn) {
      btn.setAttribute("aria-pressed", norm === "forest" ? "true" : "false");
      var lbl = btn.querySelector(".paper-swatch-label");
      if (lbl) lbl.textContent = norm === "forest" ? "Klein" : "Forest";
    }
  }

  try {
    var params = new URLSearchParams(window.location.search);
    if (params.get("embed") === "1" || params.get("present") === "1" || window.self !== window.top) {
      document.documentElement.classList.add("embedded-lab");
      isEmbedded = window.self !== window.top;
    }
    var stored = localStorage.getItem(PAPER_KEY);
    if (params.get("paper") === "forest" || stored === "forest") {
      applyPaperVariant("forest");
    }
  } catch (err) {
    // Storage can be disabled even on the standalone page.
    isEmbedded = window.self !== window.top;
    if (isEmbedded) document.documentElement.classList.add("embedded-lab");
  }

  window.addEventListener("storage", function (ev) {
    if (ev.key === PAPER_KEY) {
      applyPaperVariant(ev.newValue === "forest" ? "forest" : "klein");
    }
  });

  window.addEventListener("message", function (ev) {
    if (ev.origin !== window.location.origin) return;
    if (ev.data && ev.data.type === "sunlit-paper-variant") {
      applyPaperVariant(ev.data.variant);
    }
  });

  function wirePaperButton() {
    var current = document.documentElement.getAttribute("data-paper") === "forest" ? "forest" : "klein";
    applyPaperVariant(current);
    var btn = document.getElementById("paper-variant-btn");
    if (!btn) return;
    btn.addEventListener("click", function () {
      var next = document.documentElement.getAttribute("data-paper") === "forest" ? "klein" : "forest";
      try { localStorage.setItem(PAPER_KEY, next); } catch (_) {}
      applyPaperVariant(next);
    });
  }

  function reportHeight() {
    if (!isEmbedded) return;
    try {
      var shell = document.querySelector(".lab-shell");
      var h = shell
        ? Math.ceil(shell.getBoundingClientRect().bottom + 12)
        : Math.ceil(document.documentElement.scrollHeight);
      if (h > 200) {
        window.parent.postMessage(
          { type: "weflow-lab-height", height: h },
          window.location.origin
        );
      }
    } catch (_) {}
  }

  function wireObservers() {
    wirePaperButton();
    if (!isEmbedded) return;
    // Keyboard events inside a frame do not bubble to the surrounding dialog.
    document.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape" && !ev.defaultPrevented) {
        window.parent.postMessage({ type: "weflow-lab-escape" }, window.location.origin);
      }
    });
    reportHeight();
    if (typeof ResizeObserver !== "undefined" && document.body) {
      new ResizeObserver(reportHeight).observe(document.body);
    }
    if (typeof MutationObserver !== "undefined" && document.body) {
      new MutationObserver(function () {
        requestAnimationFrame(reportHeight);
      }).observe(document.body, { childList: true, subtree: true, attributes: true });
    }
    window.addEventListener("resize", reportHeight);
    window.addEventListener("load", reportHeight);
    setTimeout(reportHeight, 120);
    setTimeout(reportHeight, 450);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", wireObservers);
  } else {
    wireObservers();
  }
})();
