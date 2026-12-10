import { useMemo } from "react";
import { Card } from "@/components/Card";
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
      <h2 id="work-tree" className="font-medium text-foreground">
        Tree
      </h2>
      <WorkGraph
        graph={graph}
        index={index}
        label={`Tree of ${title}`}
        direction="TB"
      />
    </Card>
  );
}
