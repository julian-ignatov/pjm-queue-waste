// Shared by the server layout (inline pre-paint script) and the client ThemeToggle.

export type Theme = "light" | "dark";

export const THEME_STORAGE_KEY = "pjm-theme";
/** Fired on window whenever the theme changes, so components that read CSS variables in JS can refresh. */
export const THEME_CHANGE_EVENT = "pjm-themechange";

/**
 * Runs inline in <head> before first paint (see layout.tsx): applies the theme saved with the header toggle, else
 * light. The OS setting is ignored on purpose: the site opens in light mode unless the user picked dark.
 */
export const THEME_INIT_SCRIPT = `(function(){var t="light";try{var s=localStorage.getItem(${JSON.stringify(THEME_STORAGE_KEY)});if(s==="dark"||s==="light")t=s;}catch(e){}document.documentElement.dataset.theme=t;})();`;
