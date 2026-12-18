import { useMemo } from "react";
import { Section } from "@/components/Section";
import type { HomeIndex } from "@/lib/home";
import { decisionItems, graphOf } from "@/lib/home-visuals";
import { ItemGraph } from "./ItemGraph";

/** One decision drawn as a tree: its options, and the work under each, with their states. */
export function DecisionTree({
  decisionId,
  title,
  index,
}: {
  decisionId: string;
  title: string;
  index: HomeIndex;
}) {
  const graph = useMemo(
    () => graphOf(decisionItems(index, decisionId), index),
    [index, decisionId],
  );
  return (
    <Section id="home-tree" title="Tree" className="space-y-3 max-sm:p-4">
      <ItemGraph
        graph={graph}
        index={index}
        label={`Tree of ${title}`}
        direction="TB"
      />
    </Section>
  );
}
