"use client";

// Light/dark theme button. By default the page follows the system setting;
// clicking sets <html data-theme="light|dark"> and remembers the choice in
// localStorage ("triplite-theme"). The inline script in app/layout.tsx applies
// a saved choice before first paint.
import { useSyncExternalStore } from "react";

type Theme = "light" | "dark";

const STORAGE_KEY = "triplite-theme";
const DARK_QUERY = "(prefers-color-scheme: dark)";
// Fired after a click so every toggle on the page re-reads the theme.
const CHANGE_EVENT = "triplite-theme-change";

// The theme currently shown: the data-theme override, else the system setting.
function readTheme(): Theme {
  const forced = document.documentElement.dataset.theme;
  if (forced === "light" || forced === "dark") return forced;
  return window.matchMedia(DARK_QUERY).matches ? "dark" : "light";
}

function subscribe(onChange: () => void): () => void {
  const media = window.matchMedia(DARK_QUERY);
  media.addEventListener("change", onChange);
  window.addEventListener(CHANGE_EVENT, onChange);
  return () => {
    media.removeEventListener("change", onChange);
    window.removeEventListener(CHANGE_EVENT, onChange);
  };
}

// null on the server and during hydration, so the first client render matches
// the server HTML (a neutral label); the real theme is read after mount.
const serverSnapshot = (): Theme | null => null;

function setTheme(theme: Theme): void {
  document.documentElement.dataset.theme = theme;
  try {
    localStorage.setItem(STORAGE_KEY, theme);
  } catch {
    // Storage can be blocked (private mode, settings); the switch still works
    // for this page view.
  }
  window.dispatchEvent(new Event(CHANGE_EVENT));
}

export function ThemeToggle() {
  const theme = useSyncExternalStore(subscribe, readTheme, serverSnapshot);
  const target: Theme | null = theme === null ? null : theme === "dark" ? "light" : "dark";

  return (
    <button
      type="button"
      onClick={() => {
        if (target !== null) setTheme(target);
      }}
      aria-label={target === null ? "Switch theme" : `Switch to ${target} theme`}
      className="inline-flex min-h-11 min-w-[5.5rem] items-center gap-2 rounded-lg px-3 text-[15px] font-medium text-foreground hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background focus-visible:outline-none"
    >
      {target === "light" && <SunIcon />}
      {target === "dark" && <MoonIcon />}
      <span>{target === null ? "Theme" : target === "light" ? "Light" : "Dark"}</span>
    </button>
  );
}

function SunIcon() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      width="16"
      height="16"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
    >
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
    </svg>
  );
}

function MoonIcon() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      width="16"
      height="16"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinejoin="round"
    >
      <path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5Z" />
    </svg>
  );
}
