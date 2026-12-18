# Component Library Reference

All components live in `web/src/components/`.

## Page frame

| Component | Purpose | Key props |
|---|---|---|
| `Page` (`Page.tsx`) | Page wrapper and title row | `width` (3xl/4xl/5xl), `icon`, `title`, `badge`, `back`, `actions`, `nav` |
| `Loaded` (`Page.tsx`) | Renders children with a query's data; loading, error, and not-found states before then | `query`, `label`, `inline`, `errorFallback`, `notFound`; `bothQueries(a, b)` joins two queries |
| `Section` / `SectionEmpty` / `SectionList` | A labelled card, its empty line, its divided rows | `title`, `description`, `meta`, `action`, `icon`, `example`, `padding` |
| `Card` | Raised surface | `as` (div/section/form/aside/li), `padding` (default/compact/none); a padding class has no effect |
| `PageEmpty` (`PageStates.tsx`) | No data: icon + heading + description | `PageLoading`, `PageError`, `InlineLoading` are what `Loaded` renders |

## Actions and dialogs

| Component | Purpose | Key props |
|---|---|---|
| `Button` | Actions | `variant` (primary/secondary/destructive/quiet), `size` (default/sm/icon), `tone` (quiet only: muted/primary/destructive), `loading`, `loadingText`, `icon`, `fullWidth` |
| `IconButton` | Icon-only action, 44px target on phones | `label`, `icon`, `tone` (muted/destructive), `pending` |
| `DisclosureButton` (`ExpandChevron.tsx`) | Quiet button that shows or hides what follows | `expanded`, `onToggle`, `controls`, `size` (sm/xs) |
| `Dialog` | Modal; a bottom sheet on phones | `open`, `onClose`, `title`, `subtitle`, `size` (default/sm) |
| `DialogForm` / `ConfirmDialog` / `DialogActions` | A form with Cancel and submit; a yes/no question; other buttons | `onSubmit`, `submitLabel`, `mutation`, `tone`, `onCancel` / `confirmLabel`, `onConfirm` |
| `CopyButton`, `RadioCards` | Copy to clipboard; a choice shown as cards | |

## Forms (`form.tsx` and inputs)

`Field`, `TextField`, `Select`, `FieldGroup`, `NamedOptions`, `LabelOptions`, `FormError`, `NewPasswordFields`. Also `SegmentedControl` (`options`, `value`, `onChange`, `size` sm/default, `shape` rounded/pill), `Combobox` (`mode` single/multi, `options`, `value`, `onChange`, `allowCreate`), `PercentInput` (`value`, `onChange`, `error`), `PasswordInput`, `InlineError`, `InlineSuccess`.

## Status and display

| Component | Purpose |
|---|---|
| `ToneBadge` | A status in words on a tone (`lib/tone.ts`), with an optional icon |
| `Banner` | Notice box, `tone` warning/destructive: icon + title line, optional detail (`role` alert/status) |
| `Pill` | Small uppercase muted label (a kind, "estimate"); `GroupKindPill` wraps it |
| `PersonBadge` / `PersonAvatar` | A person's name or initial on their color; badge `size` xs/sm/base/lg |
| `StatsGrid` | Figure tiles: one row from `sm` up, two or one columns on phones |
| `UploadStatusRow`, `UnmappedCategoriesWarning`, `settle/FinalizationBanner` | Upload readiness, unmapped categories, the month's lock state |
| `ThemeToggle` | Light/system/dark radio with icons |

## Navigation and shell

| Component | Purpose |
|---|---|
| `Sidebar` | Left nav (w-56): `TierSwitch`, a `NavItem` per page of the current tier (`lib/navigation.ts`), Settings at the foot, and `LoggedInUser` |
| `TierSwitch` | The Money \| Home switch; each half opens its tier's first page |
| `BottomNav` / `MoreSheet` | Phone nav: the current tier's first four pages, then the rest, Settings and Ask in a sheet |
| `NavItem` | Sidebar link for one `NavRoute`; active: `border-l-2 border-primary bg-accent font-medium` |
| `AppLayout` (`layouts/`) | Shell: sidebar, skip link, `<main id="main-content">` outlet |
| `AuthShell` | Full-screen frame before the app opens: theme toggle, mark (logo or `warning`), title, subtitle |
| `PersonPicker` / `PersonForm` | Sign-in: choose a person, then their form |

## Date & Filters

`MonthPicker` (popover with `MonthGrid`), `MonthGrid` (12 months with year navigation), `DateRangePicker`, `transactions/TransactionFilterBar` (payer, category, tag, amount filters with active pills).

## Input Styles (`web/src/lib/input-styles.ts`)

Use these instead of raw Tailwind for inputs: `inputSurfaceClass` (border, surface, focus ring; caller sets padding), `baseInputClass` (`px-3 min-h-11 py-2`), `selectInputClass` (`py-1.5`), `percentInputClass` (`w-20 tabular-nums`), `triggerButtonClass`, `actionLinkClass`, `inputErrorClass`, `textLinkClass`.

## Icon Library

**lucide-react** (^1.88.0). All icons come from this package.

Nav icons: `LayoutDashboard`, `ArrowLeftRight`, `HandCoins`, `PieChart`, `TrendingUp`, `House`, `ListChecks`, `Upload`, `Settings`, `MessageCircle` (Ask)

Category group icons registered in `lib/category-icons.ts` — 20 icons mapped by name string. Use `getCategoryGroupIcon(iconName)` to resolve; defaults to `Tag` icon.
