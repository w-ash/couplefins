import type { ThemePreference } from "@/api/generated/model";
import { readStored, writeStored } from "@/hooks/useStoredState";

export type Theme = ThemePreference;

// Mirrored in index.html FOIT-prevention script — update both together
const STORAGE_KEY = "couplefins:theme";

const isTheme = (value: unknown): value is Theme =>
  value === "light" || value === "dark" || value === "system";

export function getStoredTheme(): Theme {
  return readStored(STORAGE_KEY, "system", { valid: isTheme });
}

export function storeTheme(theme: Theme): void {
  writeStored(STORAGE_KEY, theme);
}

export function clearStoredTheme(): void {
  writeStored(STORAGE_KEY, null);
}

export function resolveIsDark(theme: Theme): boolean {
  if (theme === "dark") return true;
  if (theme === "light") return false;
  return window.matchMedia("(prefers-color-scheme: dark)").matches;
}

export function applyTheme(theme: Theme): void {
  const isDark = resolveIsDark(theme);
  document.documentElement.classList.toggle("dark", isDark);
}
