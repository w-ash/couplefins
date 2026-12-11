import { useMemo } from "react";
import { Section } from "@/components/Section";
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
    <Section id="work-tree" title="Tree" className="space-y-3 max-sm:p-4">
      <WorkGraph
        graph={graph}
        index={index}
        label={`Tree of ${title}`}
        direction="TB"
      />
    </Section>
  );
}
