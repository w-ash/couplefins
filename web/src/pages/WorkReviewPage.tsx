import { Inbox } from "lucide-react";
import { Page } from "@/components/Page";
import {
  AgentChanges,
  HeldChanges,
  Proposals,
  YesToAll,
} from "@/components/work/ReviewSections";
import { useWorkData } from "@/hooks/useWorkData";
import { WORK_BACK } from "@/lib/work";

/** The human gate for agent writes: proposals to answer, held changes to settle, applied ones to undo. */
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
        <YesToAll />
        <Proposals />
        <HeldChanges names={index.names} />
        <AgentChanges names={index.names} />
      </div>
    </Page>
  );
}
