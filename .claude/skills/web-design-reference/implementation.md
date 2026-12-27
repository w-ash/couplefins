# Implementation Details Reference

## User Identity

`App.tsx` gates on the health check, then `GET /auth/me`, before the router mounts:
1. **upgrade** — `schema_ok` false → `UpgradeScreen` (on `AuthShell warning`)
2. **setup** — `/auth/me` is 401 and `GET /auth/persons` returns < 2 → `SetupPage`
3. **login** — `/auth/me` is 401 → `LoginPage` (`PersonPicker`, then `PersonForm`)
4. **signed in** — `/auth/me` succeeds → the router with `AppLayout`

- The session is a cookie. `useIdentityStore` (Zustand, `lib/identity.ts`) holds the signed-in person in memory only; `signedIn(onSuccess)` gives a sign-in mutation its options.
- A 401 while signed in clears the identity and re-checks `/auth/me`; a 401 before sign-in is the form's to show.

## Dark/Light Mode

### Implementation
- Class-based: `@custom-variant dark (&:where(.dark, .dark *))` in `app.css`
- Three-way preference: system / light / dark, stored in localStorage as `couplefins:theme`
- FOIT prevention: synchronous `<script>` in `index.html` `<head>` reads localStorage + matchMedia, sets `.dark` class before first paint
- `color-scheme` property on `:root` (light) and `.dark` (dark) for native browser elements
- Theme management: `web/src/lib/theme.ts` — `getStoredTheme()`, `storeTheme()`, `clearStoredTheme()`, `resolveIsDark()`, `applyTheme()`

### Rules
- Use semantic tokens via `@theme` (NOT `@theme inline` — inline bakes values at build time, breaking dark mode)
- Prefer CSS variable swaps in `:root` / `.dark` over `dark:` utility prefixes
- Listen for `matchMedia` change events when in "system" mode

## Accessibility (WCAG 2.2)

Built into the existing codebase:
- **Focus rings**: Global rule in `app.css` — all interactive elements get `2px solid var(--ring)` on `focus-visible`
- **Skip-to-content**: `.skip-to-content` link in `AppLayout`, targets `#main-content`
- **Semantic HTML**: `<button>`, `<nav aria-label>`, `<main>`, `<aside aria-label>`, `<section>`
- **Touch targets**: Primary actions min 44px (`min-h-11`)
- **Async feedback**: `aria-live="polite"` on dynamic content
- **Headings**: Sequential hierarchy, never skip levels
- **Forms**: `<label>` via `htmlFor`, `aria-describedby` for errors, `role="alert"` on `InlineError`
- **Keyboard navigation**: Full support in `Combobox`, `SegmentedControl`, `MonthGrid`, filter popovers

## UI Audit Checklist

- [ ] Typography: Satoshi loaded? No Inter or system font visible?
- [ ] Numbers: `tabular-nums` on all financial figures? Right-aligned?
- [ ] Color: warm neutrals only, no pure black/white? Semantic teal/coral?
- [ ] Spacing: `space-y-6` between sections? Varied rhythm, not uniform?
- [ ] Depth: `Card`/`Section` for cards, `nestedCardClass` nested?
- [ ] States: `Loaded` (or `PageEmpty`) for every async view?
- [ ] Dark mode: renders correctly in both modes? Native elements styled?
- [ ] Accessibility: contrast passes, focus visible, keyboard nav works?
- [ ] Finance: `formatCurrency()` used, amounts colored, status has icon + color?
- [ ] Copy: verb + object CTAs, neutral framing, no generic text?
- [ ] Components: using `Page`, `Section`, `Dialog`, the form kit, `Button`, `ToneBadge` (not ad-hoc)?
- [ ] State: URL params for filters/dates, Zustand only for identity, the chat panel, and typed adds?
