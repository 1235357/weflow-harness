(function () {
  try {
    var params = new URLSearchParams(window.location.search);
    if (params.get("embed") === "1" || params.get("present") === "1" || window.self !== window.top) {
      document.documentElement.classList.add("embedded-lab");
    }
  } catch (err) {
    document.documentElement.classList.add("embedded-lab");
  }
})();
