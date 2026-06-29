"use client";

import { useEffect, useState } from "react";

type Theme = "dark" | "light";

export function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>("dark");

  useEffect(() => {
    const current =
      (document.documentElement.getAttribute("data-theme") as Theme) || "dark";
    setTheme(current);
  }, []);

  const toggle = () => {
    const next: Theme = theme === "dark" ? "light" : "dark";
    setTheme(next);
    document.documentElement.setAttribute("data-theme", next);
    try {
      localStorage.setItem("theme", next);
    } catch {
      /* ignore storage failures */
    }
  };

  return (
    <button className="theme-toggle" onClick={toggle} aria-label="Toggle theme">
      <span>{theme === "dark" ? "🌙" : "☀️"}</span>
      {theme === "dark" ? "Dark" : "Light"}
    </button>
  );
}
