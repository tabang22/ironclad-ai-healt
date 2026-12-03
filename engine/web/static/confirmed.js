// IRONCLAD HEALTH - "email confirmed" page.
//
// Supabase sends people here after they click the link in their
// confirmation email. It adds details to the address, after "#" or "?":
//   - on success: login codes (access_token, refresh_token, ...)
//   - on failure: error, error_code, error_description
//
// Safety: this page does NOT use or keep the login codes. It removes them
// from the address bar straight away, so they are not left in the browser
// history or shown to anyone looking at the screen. The person then logs
// in normally with their email and password.
"use strict";

(function () {
  const hash = new URLSearchParams(window.location.hash.replace(/^#/, ""));
  const query = new URLSearchParams(window.location.search);
  const get = (key) => hash.get(key) || query.get(key);

  // Remove everything after the page address (codes or errors).
  window.history.replaceState(null, "", window.location.pathname);

  const error = get("error") || get("error_code");
  const show = (id) => {
    for (const s of ["checking", "confirmed", "failed"]) {
      document.getElementById(s).hidden = s !== id;
    }
  };

  if (error) {
    const code = get("error_code") || "";
    const reason = document.getElementById("failed-reason");
    if (code === "otp_expired") {
      reason.textContent = "The link has expired or has already been used.";
    } else if (get("error_description")) {
      // Shown as plain text, never as HTML.
      reason.textContent = `Supabase said: ${get("error_description")}`;
    }
    show("failed");
  } else {
    show("confirmed");
  }
})();
