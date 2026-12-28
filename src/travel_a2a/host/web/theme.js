// Light and dark theme switch, shared by every page. Each page sets the first theme in its <head>.
const root = document.documentElement;
const themeSwitch = document.getElementById("theme");
const lessMotion = matchMedia("(prefers-reduced-motion: reduce)");
let fade = null;

function applyTheme(theme) {
  root.dataset.theme = theme;
  themeSwitch.setAttribute("aria-checked", String(theme === "dark"));
}

themeSwitch.addEventListener("click", () => {
  const theme = root.dataset.theme === "dark" ? "light" : "dark";
  localStorage.setItem("theme", theme);
  if (!document.startViewTransition || lessMotion.matches) {
    applyTheme(theme);
    return;
  }
  // The browser fades the whole page at once. The class turns off each element's own color transitions meanwhile.
  root.classList.add("theme-changing");
  const current = document.startViewTransition(() => applyTheme(theme));
  fade = current;
  current.ready.catch(() => {}); // Rejected when another click replaces this fade.
  current.finished.finally(() => {
    if (fade === current) root.classList.remove("theme-changing");
  });
});

applyTheme(root.dataset.theme);
