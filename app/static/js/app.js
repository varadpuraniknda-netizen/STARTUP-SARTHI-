/**
 * Global UI helpers for Startup Sarthi (mobile navigation, toast alerts, JSON fetch).
 */
window.Sarthi = (function () {
  function toast(message, isError = false) {
    let el = document.getElementById("sarthi-toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "sarthi-toast";
      el.className = "toast";
      document.body.appendChild(el);
    }
    el.textContent = message;
    el.style.background = isError ? "#991B1B" : "#101B35";
    el.style.display = "block";
    clearTimeout(window.__sarthiToastTimer);
    window.__sarthiToastTimer = setTimeout(() => {
      el.style.display = "none";
    }, 3600);
  }

  async function api(url, method = "GET", body = null) {
    const opts = { method, headers: {} };
    if (body !== null) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    const res = await fetch(url, opts);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.error || `Request failed (${res.status})`);
    }
    return data;
  }

  function toggleSidebar() {
    const sb = document.getElementById("app-sidebar");
    if (sb) sb.classList.toggle("open");
  }

  function togglePublicNav() {
    const nav = document.getElementById("pub-links");
    if (nav) nav.classList.toggle("open");
  }

  function switchStartup(startupId) {
    if (!startupId) return;
    const url = new URL(window.location.href);
    url.searchParams.set("startup_id", startupId);
    window.location.href = url.toString();
  }

  return { toast, api, toggleSidebar, togglePublicNav, switchStartup };
})();
