import { useEffect, useState } from "react";

const THEME_STORAGE_KEY = "mnemo.theme.v1";

type ThemeOverride = "light" | "dark" | null;

function loadThemeOverride(): ThemeOverride {
  try {
    const savedTheme = window.localStorage.getItem(THEME_STORAGE_KEY);
    return savedTheme === "light" || savedTheme === "dark" ? savedTheme : null;
  } catch {
    return null;
  }
}

function prefersDarkMode(): boolean {
  return (
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-color-scheme: dark)").matches
  );
}

/** Follows the system color scheme until the user picks a theme, which is then persisted. */
export function useTheme() {
  const [themeOverride, setThemeOverride] = useState<ThemeOverride>(loadThemeOverride);
  const [systemDarkMode, setSystemDarkMode] = useState(prefersDarkMode);
  const [themeError, setThemeError] = useState("");
  const darkMode = themeOverride === null ? systemDarkMode : themeOverride === "dark";

  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    const preference = window.matchMedia("(prefers-color-scheme: dark)");
    const updateSystemTheme = () => setSystemDarkMode(preference.matches);
    preference.addEventListener("change", updateSystemTheme);
    return () => preference.removeEventListener("change", updateSystemTheme);
  }, []);

  useEffect(() => {
    document.documentElement.dataset.theme = darkMode ? "dark" : "light";
  }, [darkMode]);

  function toggleTheme() {
    const nextTheme = darkMode ? "light" : "dark";
    setThemeOverride(nextTheme);
    setThemeError("");
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, nextTheme);
    } catch {
      setThemeError("Your theme preference could not be saved in browser storage.");
    }
  }

  return { darkMode, themeError, toggleTheme };
}
