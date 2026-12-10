import { X } from "lucide-react";
import { useState } from "react";
import type { TrackerResponse, WorkItemResponse } from "@/api/generated/model";
import {
  useAddItemPlace,
  useAddLink,
  useEndItemPlace,
  useEndLink,
} from "@/api/generated/work/work";
import { Button } from "@/components/Button";
import { InlineError } from "@/components/InlineError";
import { DialogActions } from "@/components/ResponsiveDialog";
import { refusalText, useInvalidateWork } from "@/lib/work";
import { Select } from "./fields";
import { WhyField, whyOrDefault } from "./WhyField";

/** What blocks an item and where it happens: add or end each. */
export function LinksForm({
  item,
  tracker,
  names,
  onDone,
}: {
  item: WorkItemResponse;
  tracker: TrackerResponse;
  names: Map<string, string>;
  onDone: () => void;
}) {
  const invalidate = useInvalidateWork();
  const [blocker, setBlocker] = useState("");
  const [place, setPlace] = useState("");
  const [why, setWhy] = useState("");
  const mutation = { mutation: { onSuccess: invalidate } };
  const addLink = useAddLink(mutation);
  const endLink = useEndLink(mutation);
  const addPlace = useAddItemPlace(mutation);
  const endPlace = useEndItemPlace(mutation);
  const failed = [addLink, endLink, addPlace, endPlace].find((m) => m.isError);
  const reason = (fallback: string) => whyOrDefault(why, fallback);

  const links = tracker.links.filter((l) => l.item_id === item.id);
  const blockerChoices = tracker.items.filter(
    (i) =>
      i.id !== item.id &&
      !["done", "dropped", "merged"].includes(i.status) &&
      !item.blocker_ids.includes(i.id),
  );
  const placeChoices = tracker.places.filter(
    (p) => !item.place_ids.includes(p.id),
  );

  return (
    <div className="space-y-4">
      <section className="space-y-2">
        <h4 className="text-sm font-medium text-foreground">Blocked by</h4>
        {links.length === 0 && (
          <p className="text-sm text-muted-foreground">Nothing blocks it.</p>
        )}
        <ul className="space-y-1">
          {links.map((l) => (
            <Row
              key={l.id}
              label={names.get(l.blocker_id) ?? "An item"}
              onRemove={() =>
                endLink.mutate({
                  linkId: l.id,
                  data: {
                    blocker_id: l.blocker_id,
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
              {blockerChoices.map((i) => (
                <option key={i.id} value={i.id}>
                  {i.title}
                </option>
              ))}
            </Select>
          </div>
          <Button
            variant="secondary"
            disabled={!blocker}
            loading={addLink.isPending}
            onClick={() =>
              addLink.mutate(
                {
                  itemId: item.id,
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
        {item.place_ids.length === 0 && (
          <p className="text-sm text-muted-foreground">No place named.</p>
        )}
        <ul className="space-y-1">
          {item.place_ids.map((id) => (
            <Row
              key={id}
              label={names.get(id) ?? "A place"}
              onRemove={() =>
                endPlace.mutate({
                  itemId: item.id,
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
              {placeChoices.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </Select>
          </div>
          <Button
            variant="secondary"
            disabled={!place}
            loading={addPlace.isPending}
            onClick={() =>
              addPlace.mutate(
                {
                  itemId: item.id,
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
      <WhyField value={why} onChange={setWhy} />
      {failed && (
        <InlineError>
          {refusalText(failed.error, "Could not save the change")}
        </InlineError>
      )}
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
      <button
        type="button"
        onClick={onRemove}
        aria-label={`Remove ${label}`}
        className="rounded-md p-1 text-muted-foreground hover:text-foreground"
      >
        <X className="size-4" />
      </button>
    </li>
  );
}
