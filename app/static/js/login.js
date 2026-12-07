/* Login page: check the form, call POST /api/login, keep the token, go to /home. */
(function () {
  "use strict";
  var USERNAME_PATTERN = /^[a-z0-9_.]{3,30}$/;      // same rule as the server (app/users.py)

  var form = document.getElementById("login-form");
  var username = document.getElementById("username");
  var password = document.getElementById("password");
  var button = document.getElementById("login-button");
  var spinner = document.getElementById("login-spinner");
  var label = document.getElementById("login-label");
  var errorBox = document.getElementById("login-error");
  var toggle = document.getElementById("toggle-password");

  function showError(message) {
    errorBox.textContent = message;               // textContent shows the message as plain text: server text is never treated as HTML
    errorBox.classList.remove("d-none");
  }
  function hideError() { errorBox.classList.add("d-none"); }
  function setBusy(busy) {
    button.disabled = busy;
    spinner.classList.toggle("d-none", !busy);
    label.textContent = busy ? "Logging in..." : "Log in";
  }

  toggle.addEventListener("click", function () {
    var show = password.type === "password";
    password.type = show ? "text" : "password";
    toggle.textContent = show ? "Hide" : "Show";
    toggle.setAttribute("aria-pressed", show ? "true" : "false");
  });

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    hideError();

    var name = username.value.trim();
    var usernameOk = USERNAME_PATTERN.test(name);
    var passwordOk = password.value.length >= 1 && password.value.length <= 200;
    username.classList.toggle("is-invalid", !usernameOk);
    password.classList.toggle("is-invalid", !passwordOk);
    if (!usernameOk || !passwordOk) { (usernameOk ? password : username).focus(); return; }

    setBusy(true);
    Hub.request("POST", "/api/login", {username: name, password: password.value}).then(function (result) {
      if (result.status === 200 && result.data && result.data.token) {
        if (!Hub.setToken(result.data.token)) {
          setBusy(false);
          showError("Your browser is blocking session storage, so you cannot stay logged in. Allow it for this site and try again.");
          return;
        }
        window.location.assign("/home");
        return;
      }
      password.value = "";
      setBusy(false);
      showError(Hub.errorMessage(result));
      password.focus();
    });
  });

  // Already logged in? Skip the form.
  if (Hub.getToken()) {
    Hub.request("GET", "/api/me").then(function (result) {
      if (result.status === 200) { window.location.replace("/home"); } else { Hub.clearToken(); }
    });
  }
})();