import { useMemo } from "react";
import { Card } from "@/components/Card";
import { SectionHeader } from "@/components/SectionHeader";
import type { TrackerIndex } from "@/lib/work";
import { decisionItems, graphOf } from "@/lib/work-visuals";
import { WorkGraph } from "./WorkGraph";

/** One decision drawn as a tree: its options, and the work under each, with their states. */
export function DecisionTree({
  decisionId,
  title,
  index,
}: {
  decisionId: string;
  title: string;
  index: TrackerIndex;
}) {
  const graph = useMemo(
    () => graphOf(decisionItems(index, decisionId), index),
    [index, decisionId],
  );
  return (
    <Card
      as="section"
      aria-labelledby="work-tree"
      className="space-y-3 p-4 sm:p-6"
    >
      <SectionHeader id="work-tree" title="Tree" />
      <WorkGraph
        graph={graph}
        index={index}
        label={`Tree of ${title}`}
        direction="TB"
      />
    </Card>
  );
}
