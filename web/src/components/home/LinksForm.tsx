import { X } from "lucide-react";
import { useState } from "react";
import {
  useAddBlocker,
  useAddItemPlace,
  useEndBlocker,
  useEndItemPlace,
} from "@/api/generated/home/home";
import type { HomeResponse, ItemResponse } from "@/api/generated/model";
import { Button } from "@/components/Button";
import { DialogActions } from "@/components/Dialog";
import { FormError, NamedOptions, Select } from "@/components/form";
import { IconButton } from "@/components/IconButton";
import { isClosed } from "@/lib/home";
import { useSaved } from "@/lib/query-keys";
import { WhyField, whyOrDefault } from "./WhyField";

/** A blocker of the item: the link's own id, the item it waits on, and that item's title. */
export type BlockerLine = { id: string; blockerId: string; title: string };
type Choice = { id: string; title: string };

/** `LinksFormBody` from the whole-tracker read. */
export function LinksForm({
  item,
  home,
  names,
  onDone,
}: {
  item: ItemResponse;
  home: HomeResponse;
  names: Map<string, string>;
  onDone: () => void;
}) {
  return (
    <LinksFormBody
      itemId={item.id}
      blockers={home.blockers
        .filter((l) => l.item_id === item.id)
        .map((l) => ({
          id: l.id,
          blockerId: l.blocker_id,
          title: names.get(l.blocker_id) ?? "An item",
        }))}
      places={item.place_ids.map((id) => ({
        id,
        title: names.get(id) ?? "A place",
      }))}
      blockerChoices={home.items.filter(
        (i) =>
          i.id !== item.id && !isClosed(i) && !item.blocker_ids.includes(i.id),
      )}
      placeChoices={home.places
        .filter((p) => !item.place_ids.includes(p.id))
        .map((p) => ({ id: p.id, title: p.name }))}
      onDone={onDone}
    />
  );
}

/** What blocks an item and where it happens: add or end each. */
export function LinksFormBody({
  itemId,
  blockers: links,
  places,
  blockerChoices,
  placeChoices,
  onDone,
}: {
  itemId: string;
  blockers: BlockerLine[];
  places: Choice[];
  blockerChoices: Choice[];
  placeChoices: Choice[];
  onDone: () => void;
}) {
  const [blocker, setBlocker] = useState("");
  const [place, setPlace] = useState("");
  const [why, setWhy] = useState("");
  const mutation = useSaved("home");
  const addLink = useAddBlocker(mutation);
  const endLink = useEndBlocker(mutation);
  const addPlace = useAddItemPlace(mutation);
  const endPlace = useEndItemPlace(mutation);
  const failed = [addLink, endLink, addPlace, endPlace].find((m) => m.isError);
  const reason = (fallback: string) => whyOrDefault(why, fallback);

  return (
    <div className="space-y-4">
      <WhyField value={why} onChange={setWhy} />
      <section className="space-y-2">
        <h4 className="text-sm font-medium text-foreground">Blocked by</h4>
        {links.length === 0 && (
          <p className="text-sm text-muted-foreground">Nothing blocks it.</p>
        )}
        <ul className="space-y-1">
          {links.map((l) => (
            <Row
              key={l.id}
              label={l.title}
              onRemove={() =>
                endLink.mutate({
                  recordId: l.id,
                  data: {
                    blocker_id: l.blockerId,
                    why: reason("Ended the blocker"),
                  },
                })
              }
            />
          ))}
        </ul>
        <div className="flex items-end gap-2">
          <div className="flex-1">
            <Select label="Add a blocker" value={blocker} onChange={setBlocker}>
              <option value="">Choose an item</option>
              <NamedOptions records={blockerChoices} />
            </Select>
          </div>
          <Button
            variant="secondary"
            disabled={!blocker}
            loading={addLink.isPending}
            onClick={() =>
              addLink.mutate(
                {
                  itemId,
                  data: { blocker_id: blocker, why: reason("Added a blocker") },
                },
                { onSuccess: () => setBlocker("") },
              )
            }
          >
            Add
          </Button>
        </div>
      </section>
      <section className="space-y-2">
        <h4 className="text-sm font-medium text-foreground">Places</h4>
        {places.length === 0 && (
          <p className="text-sm text-muted-foreground">No place named.</p>
        )}
        <ul className="space-y-1">
          {places.map(({ id, title }) => (
            <Row
              key={id}
              label={title}
              onRemove={() =>
                endPlace.mutate({
                  itemId,
                  data: { place_id: id, why: reason("Ended the place") },
                })
              }
            />
          ))}
        </ul>
        <div className="flex items-end gap-2">
          <div className="flex-1">
            <Select label="Add a place" value={place} onChange={setPlace}>
              <option value="">Choose a place</option>
              <NamedOptions records={placeChoices} />
            </Select>
          </div>
          <Button
            variant="secondary"
            disabled={!place}
            loading={addPlace.isPending}
            onClick={() =>
              addPlace.mutate(
                {
                  itemId,
                  data: { place_id: place, why: reason("Added a place") },
                },
                { onSuccess: () => setPlace("") },
              )
            }
          >
            Add
          </Button>
        </div>
      </section>
      <FormError error={failed?.error} fallback="Could not save the change" />
      <DialogActions>
        <Button variant="secondary" onClick={onDone}>
          Done
        </Button>
      </DialogActions>
    </div>
  );
}

function Row({ label, onRemove }: { label: string; onRemove: () => void }) {
  return (
    <li className="flex items-center justify-between gap-2 rounded-lg border border-border-muted px-3 py-1.5 text-sm">
      <span>{label}</span>
      <IconButton label={`Remove ${label}`} icon={X} onClick={onRemove} />
    </li>
  );
}
