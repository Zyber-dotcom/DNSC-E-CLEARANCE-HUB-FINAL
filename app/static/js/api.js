/* Shared helpers for every page: where the login token lives, and a wrapper around fetch() for /api calls. */
(function () {
  "use strict";
  var TOKEN_KEY = "hub_token";

  // sessionStorage can be blocked (private mode, strict settings), so every access is wrapped.
  function getToken() {
    try { return window.sessionStorage.getItem(TOKEN_KEY); } catch (e) { return null; }
  }
  function setToken(token) {
    try { window.sessionStorage.setItem(TOKEN_KEY, token); return true; } catch (e) { return false; }
  }
  function clearToken() {
    try { window.sessionStorage.removeItem(TOKEN_KEY); } catch (e) { /* nothing to clear */ }
  }

  /* Calls the API. Always resolves to {status, data}; it never throws for HTTP errors.
     A network failure resolves to {status: 0, data: null}. */
  function request(method, path, body) {
    var headers = {"Accept": "application/json"};
    var options = {method: method, headers: headers, cache: "no-store"};
    var token = getToken();
    if (token) { headers["Authorization"] = "Bearer " + token; }
    if (body !== undefined) {
      headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    return fetch(path, options).then(function (response) {
      if (response.status === 204) { return {status: 204, data: null}; }
      return response.json().then(
        function (data) { return {status: response.status, data: data}; },
        function () { return {status: response.status, data: null}; });
    }).catch(function () { return {status: 0, data: null}; });
  }

  /* The error message to show a person for a failed API call. */
  function errorMessage(result) {
    if (result.status === 0) { return "Cannot reach the server. Check your connection and try again."; }
    if (result.data && result.data.error && result.data.error.message) { return result.data.error.message; }
    return "Something went wrong. Please try again.";
  }

  window.Hub = {getToken: getToken, setToken: setToken, clearToken: clearToken, request: request, errorMessage: errorMessage};
})();