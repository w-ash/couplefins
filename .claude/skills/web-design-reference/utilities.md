# Utilities & State Management Reference

## State Management

### URL-Driven State (primary pattern)

Filters, date ranges, view modes, and month navigation are all stored in URL search params — not React state or Zustand. This enables shareable URLs and browser back/forward.

Key hooks:
- `useMonthYear()` → `{ year, month }` from `?year=&month=` (`web/src/lib/format.ts`)
- `useDateRange()` → `{ startDate, endDate }` from URL params (`web/src/lib/date-range.ts`)
- `useBudgetFilters()` → `{ scope, viewMode, sortMode }` from URL params (`web/src/lib/budget-filters.ts`)
- `useTransactionFilters()` → filters + sorted results (`web/src/lib/transaction-filters.ts`)

### Zustand (identity, chat panel, and typed adds)

- `useIdentityStore` — `currentPersonId` and `currentPersonName`, in memory only; `signedIn(onSuccess)` for a sign-in mutation (`web/src/lib/identity.ts`)
- `useChatStore` — the chat panel's state (`web/src/lib/chat.ts`)
- `useTypedAdds` — names typed in Home's Add fields and not added yet (`web/src/lib/typed-adds.ts`)

### Tanstack Query (server state)

- All API calls via Orval-generated hooks in `web/src/api/generated/`; they return the response body, with no status wrapper
- Read: `const query = useGetThing(params)`, rendered through `<Loaded query={query} label="Loading the thing...">{(data) => …}</Loaded>`
- Write: `useThing(useSaved("entity", onDone))` refetches every query a change to that entity affects (`lib/query-keys.ts`); `useInvalidate("entity")` gives the same refetch to a hand-written handler.

## Utility Module Reference

| Module | Key exports |
|---|---|
| `lib/format.ts` | `formatCurrency()`, `formatPercent()`, `formatDate()`, `formatSplit()`, `plural()`, `buildSettlementLabel()`, `useMonthYear()`, `MONTHS` |
| `lib/input-styles.ts` | `inputSurfaceClass`, `baseInputClass`, `selectInputClass`, `percentInputClass`, `triggerButtonClass`, `actionLinkClass`, `inputErrorClass`, `textLinkClass` |
| `lib/theme.ts` | `getStoredTheme()`, `storeTheme()`, `clearStoredTheme()`, `resolveIsDark()`, `applyTheme()` |
| `lib/identity.ts` | `useIdentityStore`, `signedIn()` |
| `lib/persons.ts` | `usePersonMaps()` → `personNames`, `getPersonName()`, `getPersonColor()`, `getPersonIndex()`; `getPersonAccentColor()`, `getPersonBarColor()`, `getPersonChartColor()` |
| `lib/categories.tsx` | `useGroupIconMap()`, `useGroupOptions()`, `categoryOptions()`, `categoryGroupNames()` |
| `lib/category-icons.ts` | `getCategoryGroupIcon()`, `ICON_OPTIONS` |
| `lib/date-range.ts` | `monthStartEnd()`, `thisMonth()`, `lastMonth()`, `useDateRange()`, `formatRangeLabel()` |
| `lib/budget-filters.ts` | `useBudgetFilters()` → `scope`, `viewMode`, `sortMode` |
| `lib/transaction-filters.ts` | `useTransactionFilters()` → `filtered`, the filter state and setters, per-filter counts |
| `lib/adjustments.ts` | `downloadAdjustmentCsv()` |
| `lib/query-keys.ts` | `useSaved()`, `useInvalidate()`, `invalidateEntity()` |
| `lib/tone.ts` | `Tone`, `TONE_BADGE_CLASSES` |
| `lib/navigation.ts` | `MONEY`, `HOME`, `TIERS`, `HOME_ROOT`, `SETTINGS_ROUTE`, `CHAT_ROUTE`, `tierOf()`, `currentRoute()` |
| `hooks/useFeatures.ts` | `useFeatures()` → `{ chat }` from the health check |
| `hooks/useSetToggle.ts` | `useSetToggle()` → Set-based multi-select state |
| `hooks/useTemporary.ts` | `useTemporary()` → auto-resetting state (e.g., success messages) |
