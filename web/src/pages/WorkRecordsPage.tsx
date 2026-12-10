import { ArrowLeft, Plus, Users } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import type { PartyResponse, PlaceResponse } from "@/api/generated/model";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { PageHeader } from "@/components/PageHeader";
import { PageError, PageLoading } from "@/components/PageStates";
import { Pill } from "@/components/Pill";
import { ResponsiveDialog } from "@/components/ResponsiveDialog";
import { PartyForm, PlaceForm } from "@/components/work/RecordForms";
import { useWorkData } from "@/hooks/useWorkData";
import { cn } from "@/lib/cn";
import { PAGE_PADDING } from "@/lib/layout";
import { PARTY_KIND_LABELS } from "@/lib/work";

type Editing =
  | { kind: "party"; party: PartyResponse | null }
  | { kind: "place"; place: PlaceResponse | null }
  | null;

/** The parties and places the tracker names, each added or changed here. */
export function WorkRecordsPage() {
  const { tracker, persons, index, isLoading, error, refetch } = useWorkData();
  const [editing, setEditing] = useState<Editing>(null);
  const close = () => setEditing(null);
  const parties = [...(tracker?.parties ?? [])].sort((a, b) =>
    a.name.localeCompare(b.name),
  );
  const places = [...(tracker?.places ?? [])].sort((a, b) =>
    a.name.localeCompare(b.name),
  );

  return (
    <div className={cn("mx-auto max-w-3xl", PAGE_PADDING)}>
      <Link
        to="/work"
        className="mb-3 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="size-4" />
        Work
      </Link>
      <PageHeader
        icon={<Users className="size-6" />}
        title="Parties and places"
      />
      {isLoading && <PageLoading label="Loading..." />}
      {!isLoading && !tracker && (
        <PageError error={error} onRetry={() => refetch()} />
      )}
      {tracker && (
        <div className="space-y-4 sm:space-y-6">
          <RecordCard
            id="work-parties"
            title="Parties"
            empty="No parties yet."
            addLabel="Add a party"
            onAdd={() => setEditing({ kind: "party", party: null })}
          >
            {parties.map((p) => (
              <RecordRow
                key={p.id}
                name={p.name}
                detail={[
                  p.trade,
                  p.member_of_id && index.names.get(p.member_of_id),
                ]
                  .filter(Boolean)
                  .join(" · ")}
                pill={PARTY_KIND_LABELS[p.kind]}
                onEdit={() => setEditing({ kind: "party", party: p })}
              />
            ))}
          </RecordCard>
          <RecordCard
            id="work-places"
            title="Places"
            empty="No places yet."
            addLabel="Add a place"
            onAdd={() => setEditing({ kind: "place", place: null })}
          >
            {places.map((p) => (
              <RecordRow
                key={p.id}
                name={p.name}
                detail={
                  p.part_of_id ? `Part of ${index.names.get(p.part_of_id)}` : ""
                }
                onEdit={() => setEditing({ kind: "place", place: p })}
              />
            ))}
          </RecordCard>
        </div>
      )}
      <ResponsiveDialog
        open={editing?.kind === "party"}
        onClose={close}
        title={
          editing?.kind === "party" && editing.party
            ? "Change the party"
            : "Add a party"
        }
      >
        {editing?.kind === "party" && (
          <PartyForm
            party={editing.party}
            parties={parties}
            persons={persons}
            onDone={close}
          />
        )}
      </ResponsiveDialog>
      <ResponsiveDialog
        open={editing?.kind === "place"}
        onClose={close}
        title={
          editing?.kind === "place" && editing.place
            ? "Change the place"
            : "Add a place"
        }
      >
        {editing?.kind === "place" && (
          <PlaceForm place={editing.place} places={places} onDone={close} />
        )}
      </ResponsiveDialog>
    </div>
  );
}

function RecordCard({
  id,
  title,
  empty,
  addLabel,
  onAdd,
  children,
}: {
  id: string;
  title: string;
  empty: string;
  addLabel: string;
  onAdd: () => void;
  children: React.ReactNode[];
}) {
  return (
    <Card as="section" aria-labelledby={id}>
      <div className="flex items-center justify-between gap-3">
        <h2 id={id} className="font-medium text-foreground">
          {title}
        </h2>
        <Button
          size="sm"
          variant="secondary"
          icon={<Plus className="size-4" />}
          onClick={onAdd}
        >
          {addLabel}
        </Button>
      </div>
      {children.length === 0 ? (
        <p className="mt-2 text-sm text-muted-foreground">{empty}</p>
      ) : (
        <ul className="mt-2 divide-y divide-border-muted">{children}</ul>
      )}
    </Card>
  );
}

function RecordRow({
  name,
  detail,
  pill,
  onEdit,
}: {
  name: string;
  detail: string;
  pill?: string;
  onEdit: () => void;
}) {
  return (
    <li className="flex items-center justify-between gap-3 py-2.5">
      <div className="min-w-0">
        <p className="flex items-center gap-1.5 font-medium text-foreground">
          {name}
          {pill && <Pill>{pill}</Pill>}
        </p>
        {detail && <p className="text-sm text-muted-foreground">{detail}</p>}
      </div>
      <button
        type="button"
        onClick={onEdit}
        aria-label={`Change: ${name}`}
        className="min-h-8 text-xs font-medium text-primary hover:underline"
      >
        Change
      </button>
    </li>
  );
}
