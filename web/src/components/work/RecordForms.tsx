import { useState } from "react";
import type {
  PartyKind,
  PartyResponse,
  PlaceResponse,
} from "@/api/generated/model";
import {
  useCreateParty,
  useCreatePlace,
  useUpdateParty,
  useUpdatePlace,
} from "@/api/generated/work/work";
import { Button } from "@/components/Button";
import { InlineError } from "@/components/InlineError";
import { DialogActions } from "@/components/ResponsiveDialog";
import { PARTY_KIND_LABELS, refusalText, useInvalidateWork } from "@/lib/work";
import { Select, TextField } from "./fields";
import { WhyField, whyOrDefault } from "./WhyField";

const PARTY_KINDS = Object.keys(PARTY_KIND_LABELS) as PartyKind[];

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

function useSaved(onDone: () => void) {
  const invalidate = useInvalidateWork();
  return {
    mutation: {
      onSuccess: () => {
        invalidate();
        onDone();
      },
    },
  };
}

/** Add or change a party: a person, firm, or agent that does, decides, or is waited on. */
export function PartyForm({
  party,
  parties,
  persons,
  onDone,
}: {
  party: PartyResponse | null;
  parties: PartyResponse[];
  persons: { id: string; name: string }[];
  onDone: () => void;
}) {
  const [name, setName] = useState(party?.name ?? "");
  const [kind, setKind] = useState<PartyKind>(party?.kind ?? "firm");
  const [trade, setTrade] = useState(party?.trade ?? "");
  const [license, setLicense] = useState(party?.license ?? "");
  const [others, setOthers] = useState(party?.other_names.join(", ") ?? "");
  const [memberOf, setMemberOf] = useState(party?.member_of_id ?? "");
  const [personId, setPersonId] = useState(party?.person_id ?? "");
  const [why, setWhy] = useState("");
  const create = useCreateParty(useSaved(onDone));
  const update = useUpdateParty(useSaved(onDone));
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

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!canSave || mutation.isPending) return;
    if (party) {
      update.mutate({
        partyId: party.id,
        data: { changes, why: whyOrDefault(why, "Changed on the Work page") },
      });
    } else {
      create.mutate({
        data: {
          name: fields.name,
          kind,
          fields: withoutKeys(fields, "name", "kind"),
          why: whyOrDefault(why, "Added on the Work page"),
        },
      });
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <TextField label="Name" value={name} onChange={setName} />
        <Select
          label="Kind"
          value={kind}
          onChange={(v) => setKind(v as PartyKind)}
        >
          {PARTY_KINDS.map((k) => (
            <option key={k} value={k}>
              {PARTY_KIND_LABELS[k]}
            </option>
          ))}
        </Select>
        <TextField label="Trade" value={trade} onChange={setTrade} />
        <TextField label="License" value={license} onChange={setLicense} />
        <Select label="Part of" value={memberOf} onChange={setMemberOf}>
          <option value="">None</option>
          {parties
            .filter((p) => p.id !== party?.id)
            .map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
        </Select>
        <Select label="Is one of us" value={personId} onChange={setPersonId}>
          <option value="">No</option>
          {persons.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </Select>
      </div>
      <TextField
        label="Other names (comma between)"
        value={others}
        onChange={setOthers}
      />
      <WhyField value={why} onChange={setWhy} />
      {mutation.isError && (
        <InlineError>
          {refusalText(mutation.error, "Could not save the party")}
        </InlineError>
      )}
      <DialogActions>
        <Button variant="secondary" onClick={onDone}>
          Cancel
        </Button>
        <Button type="submit" disabled={!canSave} loading={mutation.isPending}>
          {party ? "Save changes" : "Add the party"}
        </Button>
      </DialogActions>
    </form>
  );
}

/** Add or change a place: a named place, part of another, in at most one area. */
export function PlaceForm({
  place,
  places,
  onDone,
}: {
  place: PlaceResponse | null;
  places: PlaceResponse[];
  onDone: () => void;
}) {
  const [name, setName] = useState(place?.name ?? "");
  const [others, setOthers] = useState(place?.other_names.join(", ") ?? "");
  const [partOf, setPartOf] = useState(place?.part_of_id ?? "");
  const [area, setArea] = useState(place?.area_key ?? "");
  const [why, setWhy] = useState("");
  const create = useCreatePlace(useSaved(onDone));
  const update = useUpdatePlace(useSaved(onDone));
  const mutation = place ? update : create;

  const fields = {
    name: name.trim(),
    other_names: names(others),
    part_of_id: partOf || null,
    area_key: area.trim() || null,
  };
  const changes = diff(place, fields);
  const canSave = fields.name !== "" && Object.keys(changes).length > 0;

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!canSave || mutation.isPending) return;
    if (place) {
      update.mutate({
        placeId: place.id,
        data: { changes, why: whyOrDefault(why, "Changed on the Work page") },
      });
    } else {
      create.mutate({
        data: {
          name: fields.name,
          fields: withoutKeys(fields, "name"),
          why: whyOrDefault(why, "Added on the Work page"),
        },
      });
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <TextField label="Name" value={name} onChange={setName} />
        <Select label="Part of" value={partOf} onChange={setPartOf}>
          <option value="">None</option>
          {places
            .filter((p) => p.id !== place?.id)
            .map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
        </Select>
        <TextField label="Area key" value={area} onChange={setArea} />
        <TextField
          label="Other names (comma between)"
          value={others}
          onChange={setOthers}
        />
      </div>
      <WhyField value={why} onChange={setWhy} />
      {mutation.isError && (
        <InlineError>
          {refusalText(mutation.error, "Could not save the place")}
        </InlineError>
      )}
      <DialogActions>
        <Button variant="secondary" onClick={onDone}>
          Cancel
        </Button>
        <Button type="submit" disabled={!canSave} loading={mutation.isPending}>
          {place ? "Save changes" : "Add the place"}
        </Button>
      </DialogActions>
    </form>
  );
}
