import { ArrowLeft, Inbox } from "lucide-react";
import { Link } from "react-router";
import { PageHeader } from "@/components/PageHeader";
import { AgentChanges, HeldChanges } from "@/components/work/ReviewSections";
import { useWorkData } from "@/hooks/useWorkData";
import { cn } from "@/lib/cn";
import { PAGE_PADDING } from "@/lib/layout";

/** The human gate for agent writes: held changes to settle, applied ones to undo. */
export function WorkReviewPage() {
  const { index } = useWorkData();
  return (
    <div className={cn("mx-auto max-w-3xl", PAGE_PADDING)}>
      <Link
        to="/work"
        className="mb-3 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="size-4" />
        Work
      </Link>
      <PageHeader icon={<Inbox className="size-6" />} title="Agent changes" />
      <div className="space-y-4 sm:space-y-6">
        <HeldChanges names={index.names} />
        <AgentChanges names={index.names} />
      </div>
    </div>
  );
}
