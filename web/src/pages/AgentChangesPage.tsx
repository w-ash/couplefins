import { Inbox } from "lucide-react";
import { AgentChanges, Proposals } from "@/components/home/ReviewSections";
import { Page } from "@/components/Page";
import { useHomeData } from "@/hooks/useHomeData";

/** Agent writes on the reader's items, each with an Undo, and the proposals left to answer. */
export function AgentChangesPage() {
  const { index } = useHomeData();
  return (
    <Page width="4xl" icon={<Inbox className="size-6" />} title="Agent changes">
      <div className="space-y-4 sm:space-y-6">
        <Proposals />
        <AgentChanges names={index.names} />
      </div>
    </Page>
  );
}
