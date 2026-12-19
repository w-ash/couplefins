/** The words Home shows, one entry per key; a key with a blank takes it as an argument. */
export const W = {
  "columns.grouped": "Grouped",
  "columns.no_room": "No room",
  "edit.no_match": "No matches",
  "filter.none": "Nothing to filter",
  "group.fold_name": (label: string, count: number) => `${label}, ${count}`,
  "group.now": "Now",
  "popover.close_name": "Close",
  "row.done_name": (title: string) => `Mark done: ${title}`,
  "row.reopen_name": (title: string) => `Reopen: ${title}`,
  "search.placeholder": "Search",
  "shell.add": "Add",
  "shell.add_name": (type: string) => `Add ${type}`,
  "state.clear_search": "Clear search",
  "state.error": "Could not load",
  "state.loading_name": "Loading",
  "state.retry": "Try again",
} as const;
