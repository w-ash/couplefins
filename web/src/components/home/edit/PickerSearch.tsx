import type { AvatarOut, PickersResponse } from "@/api/generated/model";
import { Combobox } from "@/components/Combobox";
import { NotLoaded } from "@/components/PageStates";
import { PersonAvatar } from "@/components/PersonAvatar";
import { useHomePickers } from "@/hooks/useHomePickers";
import { W } from "@/lib/home-words";

interface Choice {
  /** Null is the choice of none. */
  value: string | null;
  label: string;
  detail?: string | null;
  avatar?: AvatarOut | null;
}

/**
 * A list to search, of choices from the pickers read: each with its detail after it, or
 * with `grouped` under it. `value` is the current choice's, which is marked.
 */
export function PickerSearch<T extends Choice>({
  choices: choicesOf,
  value,
  grouped = false,
  none = W["edit.no_match"],
  onPick,
}: {
  choices: (pickers: PickersResponse) => T[];
  value?: string | null;
  grouped?: boolean;
  /** The words for no choice at all. */
  none?: string;
  onPick: (choice: T) => void;
}) {
  const pickers = useHomePickers();
  if (pickers.error && !pickers.data) {
    return (
      <NotLoaded
        inline
        error={pickers.error}
        onRetry={() => void pickers.refetch()}
      />
    );
  }
  const choices = pickers.data && choicesOf(pickers.data);
  if (choices?.length === 0) {
    return <p className="px-3 py-2 text-sm text-muted-foreground">{none}</p>;
  }
  const avatars = choices?.some((c) => c.avatar);
  // Drawn before the choices load, so focus goes to it.
  return (
    <Combobox
      mode="single"
      inline
      allowCreate={false}
      placeholder={W["search.placeholder"]}
      options={(choices ?? []).map((c) => ({
        value: c.value ?? "",
        label: c.label,
        [grouped ? "group" : "detail"]: c.detail ?? undefined,
        // A choice with no avatar among others that have one lines up with them.
        icon: c.avatar ? (
          <PersonAvatar size="xs" avatar={c.avatar} />
        ) : (
          avatars && <span className="block size-5.5" />
        ),
      }))}
      value={value ?? ""}
      onChange={(picked) => {
        const choice = choices?.find((c) => (c.value ?? "") === picked);
        if (choice) onPick(choice);
      }}
    />
  );
}
