import { Plus } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/Button";
import { ManualCreditDialog } from "@/components/house/ManualCreditDialog";
import { ManualEntriesList } from "@/components/house/ManualEntriesList";
import { Section } from "@/components/Section";
import type { Owner } from "@/lib/house";

/** Credits entered by hand: closing through escrow, an early premium. */
export function ManualCreditsSection({ owners }: { owners: Owner[] }) {
  const [open, setOpen] = useState(false);
  return (
    <Section
      id="house-credits"
      title="Recorded credits"
      description="Contributions that passed through no imported account."
      action={
        <Button
          variant="secondary"
          icon={<Plus className="size-4" />}
          onClick={() => setOpen(true)}
        >
          Record a credit
        </Button>
      }
    >
      <ManualEntriesList owners={owners} />
      <ManualCreditDialog
        open={open}
        owners={owners}
        onClose={() => setOpen(false)}
      />
    </Section>
  );
}
