import { X } from "lucide-react";
import { type ComponentProps, useState } from "react";
import {
  useAddBlocker,
  useAddItemPlace,
  useEndBlocker,
  useEndItemPlace,
} from "@/api/generated/home/home";
import type { RecordResponse } from "@/api/generated/model";
import { Button } from "@/components/Button";
import { DialogActions } from "@/components/Dialog";
import { Choices, FormError, Select } from "@/components/form";
import { IconButton } from "@/components/IconButton";
import { useSaved } from "@/lib/query-keys";
import { WhyField } from "./WhyField";

/** What blocks an item and where it happens: add or end each. */
export function LinksForm({
  record,
  placeChoices,
  onDone,
}: {
  record: RecordResponse;
  /** The places the item is not at. */
  placeChoices: ComponentProps<typeof Choices>["choices"];
  onDone: () => void;
}) {
  const { id: itemId, blockers, places } = record;
  const [blocker, setBlocker] = useState("");
  const [place, setPlace] = useState("");
  const [why, setWhy] = useState("");
  const mutation = useSaved("home");
  const addLink = useAddBlocker(mutation);
  const endLink = useEndBlocker(mutation);
  const addPlace = useAddItemPlace(mutation);
  const endPlace = useEndItemPlace(mutation);
  const failed = [addLink, endLink, addPlace, endPlace].find((m) => m.isError);
  const reason = (fallback: string) => why.trim() || fallback;

  return (
    <div className="space-y-4">
      <WhyField value={why} onChange={setWhy} />
      <section className="space-y-2">
        <h4 className="text-sm font-medium text-foreground">Blocked by</h4>
        {blockers.length === 0 && (
          <p className="text-sm text-muted-foreground">Nothing blocks it.</p>
        )}
        <ul className="space-y-1">
          {blockers.map(({ record_id, link, title }) => (
            <Row
              key={record_id}
              label={title}
              onRemove={() =>
                endLink.mutate({
                  recordId: record_id,
                  data: {
                    blocker_id: link.id,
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
              <Choices choices={record.blocker_choices} />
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
          {places.map(({ link, title }) => (
            <Row
              key={link.id}
              label={title}
              onRemove={() =>
                endPlace.mutate({
                  itemId,
                  data: { place_id: link.id, why: reason("Ended the place") },
                })
              }
            />
          ))}
        </ul>
        <div className="flex items-end gap-2">
          <div className="flex-1">
            <Select label="Add a place" value={place} onChange={setPlace}>
              <option value="">Choose a place</option>
              <Choices choices={placeChoices} />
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
