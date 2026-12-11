import { Plus, Users } from "lucide-react";
import { useState } from "react";
import type { PartyResponse, PlaceResponse } from "@/api/generated/model";
import { Button } from "@/components/Button";
import { Dialog } from "@/components/Dialog";
import { Loaded, Page } from "@/components/Page";
import { Pill } from "@/components/Pill";
import { Section, SectionEmpty, SectionList } from "@/components/Section";
import { PartyForm, PlaceForm } from "@/components/work/RecordForms";
import { RowAction } from "@/components/work/RowAction";
import { useWorkData } from "@/hooks/useWorkData";
import { dotted } from "@/lib/format";
import { PARTY_KIND_LABELS, WORK_BACK } from "@/lib/work";

type Editing =
  | { kind: "party"; party: PartyResponse | null }
  | { kind: "place"; place: PlaceResponse | null }
  | null;

/** The parties and places the tracker names, each added or changed here. */
export function WorkRecordsPage() {
  const { tracker, index, isLoading, error, refetch } = useWorkData();
  const [editing, setEditing] = useState<Editing>(null);
  const close = () => setEditing(null);
  const target = editing?.kind === "party" ? editing.party : editing?.place;
  const parties = [...(tracker?.parties ?? [])].sort((a, b) =>
    a.name.localeCompare(b.name),
  );
  const places = [...(tracker?.places ?? [])].sort((a, b) =>
    a.name.localeCompare(b.name),
  );

  return (
    <Page
      width="4xl"
      icon={<Users className="size-6" />}
      title="Parties and places"
      back={WORK_BACK}
    >
      <Loaded
        query={{ data: tracker, isLoading, error, refetch }}
        label="Loading parties and places..."
      >
        {() => (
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
                  detail={dotted(
                    p.trade,
                    p.member_of_id && index.names.get(p.member_of_id),
                  )}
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
                    p.part_of_id
                      ? `Part of ${index.names.get(p.part_of_id)}`
                      : ""
                  }
                  onEdit={() => setEditing({ kind: "place", place: p })}
                />
              ))}
            </RecordCard>
          </div>
        )}
      </Loaded>
      <Dialog
        open={editing !== null}
        onClose={close}
        title={
          editing ? `${target ? "Change" : "Add"} the ${editing.kind}` : ""
        }
      >
        {editing?.kind === "party" && (
          <PartyForm party={editing.party} parties={parties} onDone={close} />
        )}
        {editing?.kind === "place" && (
          <PlaceForm place={editing.place} places={places} onDone={close} />
        )}
      </Dialog>
    </Page>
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
    <Section
      id={id}
      title={title}
      action={
        <Button
          size="sm"
          variant="secondary"
          icon={<Plus className="size-4" />}
          onClick={onAdd}
        >
          {addLabel}
        </Button>
      }
    >
      {children.length === 0 ? (
        <SectionEmpty>{empty}</SectionEmpty>
      ) : (
        <SectionList>{children}</SectionList>
      )}
    </Section>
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
      <RowAction label="Change" item={name} onClick={onEdit} />
    </li>
  );
}
