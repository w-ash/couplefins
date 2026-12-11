import { useMemo, useState } from "react";
import type { AccountResponse } from "@/api/generated/model";
import { useGetPersons } from "@/api/generated/persons/persons";
import {
  useGetAccounts,
  useMarkAccountJoint,
  useUnmarkAccountJoint,
} from "@/api/generated/settings/settings";
import { Button } from "@/components/Button";
import { ConfirmDialog } from "@/components/Dialog";
import { HandEnteredPill, JointPill } from "@/components/GroupKindPill";
import { Loaded } from "@/components/Page";
import { PersonBadge } from "@/components/PersonBadge";
import { SectionEmpty } from "@/components/Section";
import { usePersonMaps } from "@/lib/persons";
import { useSaved } from "@/lib/query-keys";

interface LabelGroup {
  name: string;
  joint: boolean;
  handEntered: boolean;
  owners: string[];
}

function groupByLabel(accounts: AccountResponse[]): LabelGroup[] {
  const groups = new Map<string, LabelGroup>();
  for (const account of accounts) {
    const group = groups.get(account.name) ?? {
      name: account.name,
      joint: false,
      handEntered: false,
      owners: [],
    };
    if (account.hand_entered) group.handEntered = true;
    if (account.kind === "joint") group.joint = true;
    else if (
      account.owner_person_id &&
      !group.owners.includes(account.owner_person_id)
    )
      group.owners.push(account.owner_person_id);
    groups.set(account.name, group);
  }
  return [...groups.values()].sort((a, b) => a.name.localeCompare(b.name));
}

export function AccountsSettings() {
  const { data: persons } = useGetPersons();
  const { getPersonName, getPersonColor } = usePersonMaps(persons);
  const accountsQuery = useGetAccounts();
  const accounts = accountsQuery.data?.accounts ?? [];
  const groups = useMemo(() => groupByLabel(accounts), [accounts]);

  const [pending, setPending] = useState<LabelGroup | null>(null);

  const saved = useSaved("accounts", () => setPending(null));
  const markMutation = useMarkAccountJoint(saved);
  const unmarkMutation = useUnmarkAccountJoint(saved);
  const mutation = pending?.joint ? unmarkMutation : markMutation;

  const close = () => setPending(null);

  function confirm() {
    if (!pending) return;
    if (pending.joint)
      unmarkMutation.mutate({ label: encodeURIComponent(pending.name) });
    else markMutation.mutate({ data: { label: pending.name } });
  }

  return (
    <Loaded
      query={accountsQuery}
      label="Loading accounts..."
      errorFallback="Failed to load accounts."
    >
      {() => (
        <div className="space-y-3">
          {groups.length === 0 ? (
            <SectionEmpty>
              No accounts yet. They appear after your first upload.
            </SectionEmpty>
          ) : (
            <ul className="space-y-2">
              {groups.map((group) => (
                <li
                  key={group.name}
                  className="flex items-center justify-between gap-3 rounded-lg border border-border-muted px-4 py-2.5"
                >
                  <div className="flex min-w-0 flex-wrap items-center gap-2">
                    <span className="truncate text-sm font-medium text-foreground">
                      {group.name}
                    </span>
                    {group.handEntered ? (
                      <HandEnteredPill />
                    ) : group.joint ? (
                      <JointPill />
                    ) : (
                      group.owners.map((id) => (
                        <PersonBadge
                          key={id}
                          name={getPersonName(id)}
                          accentColor={getPersonColor(id)}
                          size="xs"
                        />
                      ))
                    )}
                  </div>
                  {!group.handEntered && (
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => setPending(group)}
                      aria-label={`${group.joint ? "Unmark" : "Mark joint"} ${group.name}`}
                    >
                      {group.joint ? "Unmark" : "Mark joint"}
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          )}

          <ConfirmDialog
            open={pending !== null}
            onClose={close}
            title={
              pending?.joint
                ? `Unmark ${pending.name}?`
                : `Mark ${pending?.name} joint?`
            }
            confirmLabel={pending?.joint ? "Unmark" : "Mark joint"}
            mutation={mutation}
            errorFallback="Could not update the account"
            onConfirm={confirm}
          >
            {pending?.joint
              ? "Existing rows under this label go back to the partner who uploaded them, and return to settlement."
              : "Existing rows under this label move out of settlement and lose their payer, with shares by owner. Duplicate rows both of you imported collapse to one."}
          </ConfirmDialog>
        </div>
      )}
    </Loaded>
  );
}
