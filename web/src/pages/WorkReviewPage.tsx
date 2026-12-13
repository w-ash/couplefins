import { Inbox } from "lucide-react";
import { Page } from "@/components/Page";
import { AgentChanges, Proposals } from "@/components/work/ReviewSections";
import { useWorkData } from "@/hooks/useWorkData";
import { WORK_BACK } from "@/lib/work";

/** Agent writes on the reader's items, each with an Undo, and the proposals left to answer. */
export function WorkReviewPage() {
  const { index } = useWorkData();
  return (
    <Page
      width="4xl"
      icon={<Inbox className="size-6" />}
      title="Agent changes"
      back={WORK_BACK}
    >
      <div className="space-y-4 sm:space-y-6">
        <Proposals />
        <AgentChanges names={index.names} />
      </div>
    </Page>
  );
}
