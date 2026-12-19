/** The words Home shows, one entry per key; a key with a blank takes it as an argument. */
export const W = {
  "columns.grouped": "Grouped",
  "columns.no_room": "No room",
  "edit.no_match": "No matches",
  "filter.none": "Nothing to filter",
  "group.fold_name": (label: string, count: number) => `${label}, ${count}`,
  "group.now": "Now",
  "nav.people": "People and firms",
  "nav.places": "Places",
  "nav.projects": "Projects",
  "popover.close_name": "Close",
  "record.back_name": (title: string) => `Back to ${title}`,
  "record.close_name": "Close details",
  "record.close_tip": "Close",
  /** The separator between a record page's crumbs. */
  "record.crumb": " › ",
  /** The separator before a value's detail. */
  "record.detail": " · ",
  "record.empty_value": "—",
  "record.fallback": "Fallback",
  "record.history": (count: number) => `History ${count}`,
  "record.more": "More",
  "record.more_name": (title: string) => `More: ${title}`,
  "record.not_found": "Not found",
  "record.notes": "Notes",
  "record.options": "Options",
  "record.open_page_name": (title: string) => `Open page: ${title}`,
  "record.open_page_tip": "Open page",
  "record.panel_name": "Details",
  "row.action_name": (label: string, object: string) => `${label}: ${object}`,
  "row.done_name": (title: string) => `Mark done: ${title}`,
  "row.reopen_name": (title: string) => `Reopen: ${title}`,
  "search.placeholder": "Search",
  "shell.add": "Add",
  "shell.add_name": (type: string) => `Add ${type}`,
  "shell.crumb_name": "Breadcrumb",
  "state.clear_search": "Clear search",
  "state.error": "Could not load",
  "state.loading_name": "Loading",
  "state.retry": "Try again",
  "table.decision": "Decision",
  "toast.changed_since": (subject: string) =>
    `${subject}: changed since, not undone`,
  "toast.close_name": "Close",
  "toast.close_tip": "Close",
  "toast.done": (title: string) => `${title}: done`,
  "toast.hint": (mac: boolean) => `Press ${mac ? "⌘Z" : "Ctrl+Z"} to undo.`,
  "toast.refused": (title: string, message: string | null) =>
    `${title}: ${message ?? "not saved"}`,
  "toast.reopened": (title: string) => `${title}: reopened`,
  "toast.undo": "Undo",
  /** Without a subject, the server's message alone. */
  "toast.undo_failed": (subject: string | undefined, message: string | null) =>
    subject
      ? `${subject}: ${message ?? "not undone"}`
      : (message ?? "Not undone"),
  "toast.undone": (subject: string) => `${subject}: undone`,
  "toast.yes_no": (title: string, yes: boolean) =>
    `${title}: ${yes ? "yes" : "no"}`,
} as const;
