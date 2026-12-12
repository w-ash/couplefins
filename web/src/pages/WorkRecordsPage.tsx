import { Plus, Users } from "lucide-react";
import { type ReactNode, useState } from "react";
import type {
  PartyKind,
  PartyResponse,
  PlaceResponse,
} from "@/api/generated/model";
import { Button } from "@/components/Button";
import { Dialog } from "@/components/Dialog";
import { TextField } from "@/components/form";
import { Loaded, Page } from "@/components/Page";
import { Section, SectionEmpty, SectionList } from "@/components/Section";
import { PartyForm, PlaceForm } from "@/components/work/RecordForms";
import { RowAction } from "@/components/work/RowAction";
import { useWorkData } from "@/hooks/useWorkData";
import { dotted } from "@/lib/format";
import { PARTY_KIND_GROUPS, type TrackerIndex, WORK_BACK } from "@/lib/work";

type Editing =
  | { kind: "party"; party: PartyResponse | null }
  | { kind: "place"; place: PlaceResponse | null }
  | null;

const byName = (a: { name: string }, b: { name: string }) =>
  a.name.localeCompare(b.name);

/** Whether a party's name, other names, or trade hold the search, case ignored. */
function matches(party: PartyResponse, search: string): boolean {
  const words = search.trim().toLowerCase();
  return [party.name, ...party.other_names, party.trade ?? ""].some((text) =>
    text.toLowerCase().includes(words),
  );
}

/** The parties and places the tracker names, each added or changed here. */
export function WorkRecordsPage() {
  const { tracker, index, isLoading, error, refetch } = useWorkData();
  const [editing, setEditing] = useState<Editing>(null);
  const close = () => setEditing(null);
  const target = editing?.kind === "party" ? editing.party : editing?.place;
  const parties = [...(tracker?.parties ?? [])].sort(byName);
  const places = [...(tracker?.places ?? [])].sort(byName);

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
              addLabel="Add a party"
              onAdd={() => setEditing({ kind: "party", party: null })}
            >
              {parties.length === 0 ? (
                <SectionEmpty>No parties yet.</SectionEmpty>
              ) : (
                <PartyGroups
                  parties={parties}
                  index={index}
                  onEdit={(party) => setEditing({ kind: "party", party })}
                />
              )}
            </RecordCard>
            <RecordCard
              id="work-places"
              title="Places"
              addLabel="Add a place"
              onAdd={() => setEditing({ kind: "place", place: null })}
            >
              {places.length === 0 ? (
                <SectionEmpty>No places yet.</SectionEmpty>
              ) : (
                <SectionList>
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
                </SectionList>
              )}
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

/** The parties found by the search, in one group per kind, people first. */
function PartyGroups({
  parties,
  index,
  onEdit,
}: {
  parties: PartyResponse[];
  index: TrackerIndex;
  onEdit: (party: PartyResponse) => void;
}) {
  const [search, setSearch] = useState("");
  const found = parties.filter((p) => matches(p, search));
  const groups = (Object.keys(PARTY_KIND_GROUPS) as PartyKind[])
    .map((kind) => ({ kind, members: found.filter((p) => p.kind === kind) }))
    .filter((g) => g.members.length > 0);
  return (
    <div className="space-y-4">
      <TextField
        label="Find a party"
        type="search"
        placeholder="Name, other name, or trade"
        value={search}
        onChange={setSearch}
      />
      {groups.length === 0 && (
        <SectionEmpty>No party matches “{search.trim()}”.</SectionEmpty>
      )}
      {groups.map(({ kind, members }) => (
        <section key={kind} aria-label={PARTY_KIND_GROUPS[kind]}>
          <h3 className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
            {PARTY_KIND_GROUPS[kind]} · {members.length}
          </h3>
          <SectionList>
            {members.map((p) => (
              <RecordRow
                key={p.id}
                name={p.name}
                detail={dotted(
                  p.trade,
                  p.member_of_id && index.names.get(p.member_of_id),
                )}
                onEdit={() => onEdit(p)}
              />
            ))}
          </SectionList>
        </section>
      ))}
    </div>
  );
}

function RecordCard({
  id,
  title,
  addLabel,
  onAdd,
  children,
}: {
  id: string;
  title: string;
  addLabel: string;
  onAdd: () => void;
  children: ReactNode;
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
      {children}
    </Section>
  );
}

function RecordRow({
  name,
  detail,
  onEdit,
}: {
  name: string;
  detail: string;
  onEdit: () => void;
}) {
  return (
    <li className="flex items-center justify-between gap-3 py-2.5">
      <div className="min-w-0">
        <p className="font-medium text-foreground">{name}</p>
        {detail && <p className="text-sm text-muted-foreground">{detail}</p>}
      </div>
      <RowAction label="Change" item={name} onClick={onEdit} />
    </li>
  );
}
