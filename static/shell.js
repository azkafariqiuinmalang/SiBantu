/* Jam WIB pada header. Hanya tampilan; tidak memengaruhi data kejadian. */
"use strict";

(() => {
  const clocks = document.querySelectorAll("[data-clock]");
  if (!clocks.length) return;
  const format = new Intl.DateTimeFormat("id-ID", {
    timeZone: "Asia/Jakarta", day: "2-digit", month: "short", year: "numeric",
    hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
  });
  const tick = () => {
    const now = new Date();
    const text = format.format(now).replace(/\./g, ":").replace(" pukul ", " · ");
    clocks.forEach(clock => {
      clock.textContent = text;
      clock.dateTime = now.toISOString();
    });
  };
  tick();
  setInterval(tick, 1000);
})();

/* Pilih tema terang/gelap. Pilihan disimpan di browser ini; tanpa pilihan, tema mengikuti sistem. */
(() => {
  const root = document.documentElement;
  const media = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;
  const stored = () => { try { return localStorage.getItem("sibantu-theme"); } catch (error) { return null; } };
  const buttons = document.querySelectorAll("[data-theme-toggle]");

  function apply(theme, persist) {
    root.setAttribute("data-theme", theme);
    if (persist) { try { localStorage.setItem("sibantu-theme", theme); } catch (error) { /* tetap berjalan */ } }
    buttons.forEach(button => {
      const dark = theme === "dark";
      const label = button.querySelector("[data-theme-label]");
      if (label) label.textContent = dark ? "Tema terang" : "Tema gelap";
      button.setAttribute("aria-label", dark ? "Ganti ke tema terang" : "Ganti ke tema gelap");
    });
    document.dispatchEvent(new CustomEvent("sibantu:themechange", { detail: { theme } }));
  }

  apply(root.getAttribute("data-theme") === "dark" ? "dark" : "light", false);
  buttons.forEach(button => button.addEventListener("click", () => {
    apply(root.getAttribute("data-theme") === "dark" ? "light" : "dark", true);
  }));
  if (media && media.addEventListener) {
    media.addEventListener("change", event => {
      const choice = stored();
      if (choice !== "dark" && choice !== "light") apply(event.matches ? "dark" : "light", false);
    });
  }
})();
