import { useState } from "react";
import {
  useCreateParty,
  useCreatePlace,
  useUpdateParty,
  useUpdatePlace,
} from "@/api/generated/home/home";
import type {
  PartyFormOut,
  PartyKind,
  PlaceFormOut,
} from "@/api/generated/model";
import { DialogForm } from "@/components/Dialog";
import {
  FieldGroup,
  LabelOptions,
  NamedOptions,
  Select,
  TextField,
} from "@/components/form";
import { useHomeData } from "@/hooks/useHomeData";
import { PARTY_KIND_LABELS } from "@/lib/home";
import { useSaved } from "@/lib/query-keys";
import type { Named } from "./ItemForm";
import { WhyField, whyOrDefault } from "./WhyField";

/** A party's values as the form edits them: the record read's `form`, or an old party. */
export type PartyValues = Omit<
  PartyFormOut,
  "form_kind" | "reach_by_id" | "referred_by_id"
>;
/** A place's values as the form edits them. */
export type PlaceValues = Omit<PlaceFormOut, "form_kind">;

const names = (text: string) =>
  text
    .split(",")
    .map((n) => n.trim())
    .filter(Boolean);

/** Only the fields that differ from the record, so the change log holds real changes. */
function diff<T extends Record<string, unknown>>(
  before: T | null,
  after: T,
): Partial<T> {
  if (!before) return after;
  return Object.fromEntries(
    Object.entries(after).filter(
      ([k, v]) => JSON.stringify(v) !== JSON.stringify(before[k] ?? null),
    ),
  ) as Partial<T>;
}

/** The create request names these apart from its other fields. */
function withoutKeys<T extends object, K extends keyof T>(
  record: T,
  ...keys: K[]
): Omit<T, K> {
  const rest = { ...record };
  for (const k of keys) delete rest[k];
  return rest;
}

interface PartyFormProps {
  party: PartyValues | null;
  parties: Named[];
  onDone: () => void;
}

/** `PartyFormBody` with the people of the whole-tracker read. */
export function PartyForm(props: PartyFormProps) {
  const { persons } = useHomeData();
  return <PartyFormBody {...props} persons={persons} />;
}

/** Add or change a party: a person, firm, or agent that does, decides, or is waited on. */
export function PartyFormBody({
  party,
  parties,
  persons,
  onDone,
}: PartyFormProps & { persons: Named[] }) {
  const [name, setName] = useState(party?.name ?? "");
  const [kind, setKind] = useState<PartyKind>(party?.kind ?? "firm");
  const [trade, setTrade] = useState(party?.trade ?? "");
  const [license, setLicense] = useState(party?.license ?? "");
  const [others, setOthers] = useState(party?.other_names.join(", ") ?? "");
  const [memberOf, setMemberOf] = useState(party?.member_of_id ?? "");
  const [personId, setPersonId] = useState(party?.person_id ?? "");
  const [why, setWhy] = useState("");
  const saved = useSaved("home", onDone);
  const create = useCreateParty(saved);
  const update = useUpdateParty(saved);
  const mutation = party ? update : create;

  const fields = {
    name: name.trim(),
    kind,
    trade: trade.trim() || null,
    license: license.trim() || null,
    other_names: names(others),
    member_of_id: memberOf || null,
    person_id: personId || null,
  };
  const changes = diff(party, fields);
  const canSave = fields.name !== "" && Object.keys(changes).length > 0;

  function save() {
    if (party) {
      update.mutate({
        partyId: party.id,
        data: { changes, why: whyOrDefault(why, "Changed on the Home page") },
      });
    } else {
      create.mutate({
        data: {
          name: fields.name,
          kind,
          fields: withoutKeys(fields, "name", "kind"),
          why: whyOrDefault(why, "Added on the Home page"),
        },
      });
    }
  }

  return (
    <DialogForm
      onSubmit={save}
      canSave={canSave}
      mutation={mutation}
      errorFallback="Could not save the party"
      submitLabel={party ? "Save changes" : "Add the party"}
      onCancel={onDone}
    >
      <FieldGroup>
        <TextField label="Name" value={name} onChange={setName} />
        <Select
          label="Kind"
          value={kind}
          onChange={(v) => setKind(v as PartyKind)}
        >
          <LabelOptions labels={PARTY_KIND_LABELS} />
        </Select>
        <TextField label="Trade" value={trade} onChange={setTrade} />
        <TextField label="License" value={license} onChange={setLicense} />
        <Select label="Part of" value={memberOf} onChange={setMemberOf}>
          <option value="">None</option>
          <NamedOptions records={parties.filter((p) => p.id !== party?.id)} />
        </Select>
        <Select label="Is one of us" value={personId} onChange={setPersonId}>
          <option value="">No</option>
          <NamedOptions records={persons} />
        </Select>
      </FieldGroup>
      <TextField
        label="Other names (comma between)"
        value={others}
        onChange={setOthers}
      />
      <WhyField value={why} onChange={setWhy} />
    </DialogForm>
  );
}

/** Add or change a place: a named place, part of another, in at most one area. */
export function PlaceForm({
  place,
  places,
  partOfId = null,
  onDone,
}: {
  place: PlaceValues | null;
  places: Named[];
  /** The place a new place is part of. */
  partOfId?: string | null;
  onDone: () => void;
}) {
  const [name, setName] = useState(place?.name ?? "");
  const [others, setOthers] = useState(place?.other_names.join(", ") ?? "");
  const [partOf, setPartOf] = useState(place?.part_of_id ?? partOfId ?? "");
  const [area, setArea] = useState(place?.area_key ?? "");
  const [why, setWhy] = useState("");
  const saved = useSaved("home", onDone);
  const create = useCreatePlace(saved);
  const update = useUpdatePlace(saved);
  const mutation = place ? update : create;

  const fields = {
    name: name.trim(),
    other_names: names(others),
    part_of_id: partOf || null,
    area_key: area.trim() || null,
  };
  const changes = diff(place, fields);
  const canSave = fields.name !== "" && Object.keys(changes).length > 0;

  function save() {
    if (place) {
      update.mutate({
        placeId: place.id,
        data: { changes, why: whyOrDefault(why, "Changed on the Home page") },
      });
    } else {
      create.mutate({
        data: {
          name: fields.name,
          fields: withoutKeys(fields, "name"),
          why: whyOrDefault(why, "Added on the Home page"),
        },
      });
    }
  }

  return (
    <DialogForm
      onSubmit={save}
      canSave={canSave}
      mutation={mutation}
      errorFallback="Could not save the place"
      submitLabel={place ? "Save changes" : "Add the place"}
      onCancel={onDone}
    >
      <FieldGroup>
        <TextField label="Name" value={name} onChange={setName} />
        <Select label="Part of" value={partOf} onChange={setPartOf}>
          <option value="">None</option>
          <NamedOptions records={places.filter((p) => p.id !== place?.id)} />
        </Select>
        <TextField label="Area key" value={area} onChange={setArea} />
        <TextField
          label="Other names (comma between)"
          value={others}
          onChange={setOthers}
        />
      </FieldGroup>
      <WhyField value={why} onChange={setWhy} />
    </DialogForm>
  );
}
