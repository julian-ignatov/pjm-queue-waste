// Shared by the server layout (inline pre-paint script) and the client ThemeToggle.

export type Theme = "light" | "dark";

export const THEME_STORAGE_KEY = "pjm-theme";
/** Fired on window whenever the theme changes, so components that read CSS variables in JS can refresh. */
export const THEME_CHANGE_EVENT = "pjm-themechange";

/**
 * Runs inline in <head> before first paint (see layout.tsx): applies the saved theme, else the OS setting,
 * and keeps following the OS setting until the user picks a theme with the toggle.
 */
export const THEME_INIT_SCRIPT = `(function(){try{
var k=${JSON.stringify(THEME_STORAGE_KEY)},d=document.documentElement,m=window.matchMedia("(prefers-color-scheme: dark)");
var apply=function(){var s=localStorage.getItem(k);d.dataset.theme=(s==="light"||s==="dark")?s:(m.matches?"dark":"light");};
apply();
m.addEventListener("change",function(){if(!localStorage.getItem(k)){apply();window.dispatchEvent(new Event(${JSON.stringify(THEME_CHANGE_EVENT)}));}});
}catch(e){}})();`;
