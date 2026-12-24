(function () {
  var isEmbedded = false;
  try {
    var params = new URLSearchParams(window.location.search);
    if (params.get("embed") === "1" || params.get("present") === "1" || window.self !== window.top) {
      document.documentElement.classList.add("embedded-lab");
      isEmbedded = window.self !== window.top;
    }
  } catch (err) {
    document.documentElement.classList.add("embedded-lab");
    isEmbedded = true;
  }

  if (!isEmbedded) return;

  function reportHeight() {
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
