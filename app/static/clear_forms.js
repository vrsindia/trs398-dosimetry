/* Add a Clear button next to Calculate/Convert on every form */
(function () {
  function pathOnly() {
    return (window.location.pathname || "/").split("?")[0];
  }

  function addClearButtons() {
    var path = pathOnly();
    document.querySelectorAll(".form-actions").forEach(function (div) {
      if (div.querySelector("[data-clear-btn]")) return;
      var submit =
        div.querySelector('button[type="submit"]') ||
        div.querySelector("button.btn-primary");
      if (!submit) return;
      // Skip pure navigation-only bars without a real form action
      var form = div.closest("form");
      if (!form) return;

      var b = document.createElement("button");
      b.type = "button";
      b.className = "btn btn-secondary";
      b.setAttribute("data-clear-btn", "1");
      b.textContent = "Clear";
      b.title = "Clear form and results";
      b.addEventListener("click", function () {
        // Prefer GET to same path (drops POST results)
        window.location.href = path;
      });
      submit.insertAdjacentElement("afterend", b);
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", addClearButtons);
  } else {
    addClearButtons();
  }
})();
