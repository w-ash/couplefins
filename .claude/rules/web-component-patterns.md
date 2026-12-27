---
paths:
  - "web/src/components/**"
  - "web/src/pages/**"
  - "web/src/layouts/**"
---
# Component Primitives

Use shared building blocks — never hand-roll equivalent styling inline.

- **Pages**: `<Page width icon title badge? back? actions? nav?>` from `@/components/Page` — never hand-roll the wrapper or h1. Home pages take their title row and h1 from `HomeHeader` (`@/pages/home/HomeHeader`) instead, at full width
- **Async states**: `<Loaded query label inline? errorFallback? notFound?>{(data) => …}</Loaded>` from `@/components/Page`; `PageEmpty` from `@/components/PageStates`
- **Cards**: `<Section title description? meta? action? icon? padding?>` for a labelled card, with `SectionEmpty` and `SectionList`; `<Card padding>` (default/compact/none) otherwise — a padding class has no effect; nested cards use `nestedCardClass`
- **Dialogs**: `<Dialog open onClose title size?>` (a bottom sheet on phones); `<DialogForm>` for a form, `<ConfirmDialog>` for yes/no, `<DialogActions>` for other buttons
- **Forms**: `Field`, `TextField`, `Select`, `FieldGroup`, `FormError`, and the rest of `@/components/form`; inputs compose from `baseInputClass` / `selectInputClass` in `@/lib/input-styles`; `<PercentInput>` for a percent
- **Buttons**: `<Button>` (primary/secondary/destructive, or `quiet` with a `tone`); `<IconButton label icon>` for an icon-only action; `<DisclosureButton>` (`@/components/ExpandChevron`) to show or hide what follows
- **Status**: `<ToneBadge tone icon?>` (tones in `@/lib/tone`), `<Banner tone title>`, `<Pill>`; `<InlineError>` / `<InlineSuccess>` for inline feedback
- **Segmented controls**: `<SegmentedControl>` (shapes: rounded/pill, sizes: default/sm); **Stats row**: `<StatsGrid>`
- **Hero cards**: compose from `heroCardClass` in `@/lib/layout` (settlement status, key figures)
- **Class concatenation**: use `cn()` from `@/lib/cn` — never `${className ?? ""}` template literals
- **Table header rows**: use `tableHeaderRowClass` from `@/lib/layout` on `<tr>` inside `<thead>`
- **Popovers**: `z-50`, `mt-1.5` offset, single-section `rounded-lg`, multi-section `rounded-xl`
