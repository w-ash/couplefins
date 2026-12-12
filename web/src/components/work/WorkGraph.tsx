import { useId, useMemo, useState } from "react";
import { useNavigate } from "react-router";
import type { WorkItemResponse } from "@/api/generated/model";
import { ChartLegend } from "@/components/charts";
import { DisclosureButton } from "@/components/ExpandChevron";
import { cn } from "@/lib/cn";
import { stateTone, type Tone } from "@/lib/tone";
import {
  isClosed,
  STATUS_LABELS,
  stateLabel,
  type TrackerIndex,
  TYPE_LABELS,
} from "@/lib/work";
import {
  type EdgeKind,
  layoutGraph,
  type MapEdge,
  type MapGraph,
  openPath,
  type PlacedEdge,
  type PlacedNode,
} from "@/lib/work-visuals";

const STRIPE: Record<Tone, string> = {
  destructive: "fill-destructive",
  warning: "fill-warning",
  primary: "fill-primary",
  muted: "fill-muted-foreground/40",
};

const PILL: Record<Tone, [string, string]> = {
  destructive: ["fill-destructive-muted", "fill-destructive-muted-foreground"],
  warning: ["fill-warning-muted", "fill-warning-muted-foreground"],
  primary: ["fill-primary-muted", "fill-primary-muted-foreground"],
  muted: ["fill-muted", "fill-muted-foreground"],
};

const KIND_WORDS: Record<EdgeKind, string> = {
  parent: "Part of",
  option: "Option of",
  blocker: "Waits on",
};

/** One link in words: "Pour the pad waits on Fix the fence". */
function edgeWords(
  edge: MapEdge,
  items: Map<string, WorkItemResponse>,
): string {
  const from = items.get(edge.from);
  const to = items.get(edge.to);
  const verb =
    edge.kind === "blocker"
      ? "waits on"
      : edge.kind === "option"
        ? "is an option of"
        : "is part of";
  const text = `${to?.title} ${verb} ${from?.title}`;
  if (!edge.broken) return text;
  const gone = [from, to].find(
    (i) => i && (i.status === "dropped" || i.status === "merged"),
  );
  return gone
    ? `${text}. Broken: ${gone.title} is ${STATUS_LABELS[gone.status]}`
    : text;
}

function pathOf(edge: PlacedEdge): string {
  return edge.points
    .map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)},${p.y.toFixed(1)}`)
    .join(" ");
}

function midpoint(edge: PlacedEdge): { x: number; y: number } {
  const pts = edge.points;
  if (pts.length % 2 === 1) return pts[(pts.length - 1) / 2];
  const a = pts[pts.length / 2 - 1];
  const b = pts[pts.length / 2];
  return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
}

function Edge({ edge, arrow }: { edge: PlacedEdge; arrow: string }) {
  const mid = edge.broken ? midpoint(edge) : null;
  return (
    <g
      data-edge
      data-kind={edge.kind}
      data-from={edge.from}
      data-to={edge.to}
      data-broken={edge.broken ? "true" : "false"}
    >
      <path
        d={pathOf(edge)}
        fill="none"
        strokeWidth={edge.broken ? 2 : 1.5}
        strokeDasharray={edge.kind === "option" ? "4 3" : undefined}
        strokeLinejoin="round"
        className={
          edge.broken
            ? "stroke-destructive"
            : edge.kind === "blocker"
              ? "stroke-muted-foreground"
              : "stroke-border"
        }
        markerEnd={
          edge.kind === "blocker"
            ? `url(#${arrow}-${edge.broken ? "broken" : "wait"})`
            : undefined
        }
      />
      {mid && (
        <g transform={`translate(${mid.x},${mid.y})`} aria-hidden>
          <circle r={7} className="fill-card stroke-destructive" />
          <path
            d="M-3,-3 L3,3 M3,-3 L-3,3"
            strokeWidth={1.75}
            strokeLinecap="round"
            className="stroke-destructive"
          />
        </g>
      )}
    </g>
  );
}

function Node({
  node,
  path,
  onOpen,
}: {
  node: PlacedNode;
  path: string | null;
  onOpen: (path: string) => void;
}) {
  const { item, lines, width, height } = node;
  const tone = stateTone(item.state);
  const ended = isClosed(item);
  const state = stateLabel(item.state);
  const pillWidth = Math.min(width - 16, 14 + state.length * 6.2);
  const body = (
    <g transform={`translate(${node.x - width / 2},${node.y - height / 2})`}>
      <title>{`${item.title} · ${TYPE_LABELS[item.type]} · ${state}`}</title>
      <rect
        width={width}
        height={height}
        rx={8}
        strokeWidth={1}
        strokeDasharray={ended ? "3 3" : undefined}
        className="fill-card stroke-border"
      />
      <rect
        x={0}
        y={8}
        width={3}
        height={height - 16}
        rx={1.5}
        className={STRIPE[tone]}
      />
      {/* Each text ends in a space, so the words of one part never run into the next's. */}
      <text
        x={12}
        y={18}
        className="fill-muted-foreground text-[9.5px] font-medium uppercase tracking-wide"
      >
        {`${TYPE_LABELS[item.type]} `}
      </text>
      <text
        x={12}
        y={36}
        className={cn(
          "text-[12.5px] font-medium",
          ended ? "fill-muted-foreground" : "fill-foreground",
        )}
      >
        {lines.map((line, i) => (
          <tspan key={line} x={12} dy={i === 0 ? 0 : 16}>
            {`${line} `}
          </tspan>
        ))}
      </text>
      <g transform={`translate(10,${height - 26})`}>
        <rect width={pillWidth} height={18} rx={9} className={PILL[tone][0]} />
        <text
          x={7}
          y={12.5}
          className={cn("text-[11px] font-medium", PILL[tone][1])}
        >
          {state}
        </text>
      </g>
    </g>
  );
  if (!path) return <g data-node={item.id}>{body}</g>;
  return (
    <a
      href={path}
      data-node={item.id}
      aria-label={`${TYPE_LABELS[item.type]}: ${item.title}, ${state}`}
      className="cursor-pointer focus-visible:outline-2 focus-visible:outline-ring"
      onClick={(event) => {
        event.preventDefault();
        onOpen(path);
      }}
    >
      {body}
    </a>
  );
}

function Legend({ kinds, broken }: { kinds: Set<EdgeKind>; broken: boolean }) {
  const entries: {
    key: string;
    label: string;
    className: string;
    dash?: string;
    arrow?: boolean;
  }[] = [];
  for (const kind of ["parent", "option", "blocker"] as const) {
    if (!kinds.has(kind)) continue;
    entries.push({
      key: kind,
      label: KIND_WORDS[kind],
      className:
        kind === "blocker" ? "stroke-muted-foreground" : "stroke-border",
      dash: kind === "option" ? "4 3" : undefined,
      arrow: kind === "blocker",
    });
  }
  if (broken) {
    entries.push({
      key: "broken",
      label: "Broken: links a dropped or merged item",
      className: "stroke-destructive",
    });
  }
  if (entries.length === 0) return null;
  return (
    <ChartLegend
      items={entries.map((e) => ({
        label: e.label,
        swatch: (
          <svg width={22} height={10} aria-hidden>
            <path
              d="M1,5 L21,5"
              strokeWidth={e.key === "broken" ? 2 : 1.5}
              strokeDasharray={e.dash}
              className={e.className}
            />
            {e.arrow && (
              <path
                d="M16,1.5 L21,5 L16,8.5"
                fill="none"
                strokeWidth={1.5}
                className={e.className}
              />
            )}
          </svg>
        ),
      }))}
    />
  );
}

/**
 * Items and their links, laid out by dagre: what an item is part of comes before it, and
 * what it waits on comes before it with an arrow. A broken link is red, marked with a
 * cross, and named in the list of links below the drawing.
 */
export function WorkGraph({
  graph,
  label,
  index,
  direction = "LR",
  listLinks = true,
}: {
  graph: MapGraph;
  label: string;
  index: TrackerIndex;
  direction?: "LR" | "TB";
  /** Show "Links in words" under the drawing; off where the page words the links itself. */
  listLinks?: boolean;
}) {
  const navigate = useNavigate();
  const [wordsOpen, setWordsOpen] = useState(false);
  const arrow = useId().replaceAll(":", "");
  const layout = useMemo(
    () => layoutGraph(graph, direction),
    [graph, direction],
  );
  const items = useMemo(
    () => new Map(graph.items.map((i) => [i.id, i])),
    [graph],
  );
  const kinds = new Set(graph.edges.map((e) => e.kind));
  const broken = graph.edges.filter((e) => e.broken);
  return (
    <div className="space-y-3">
      <Legend kinds={kinds} broken={broken.length > 0} />
      <figure
        aria-label={label}
        className="overflow-x-auto rounded-lg border border-border-muted bg-background/40 p-2"
      >
        <svg
          width={layout.width}
          height={layout.height}
          viewBox={`0 0 ${layout.width} ${layout.height}`}
          className="mx-auto block font-sans"
        >
          <title>{label}</title>
          <defs>
            {(["wait", "broken"] as const).map((kind) => (
              <marker
                key={kind}
                id={`${arrow}-${kind}`}
                viewBox="0 0 10 10"
                refX={9}
                refY={5}
                markerWidth={7}
                markerHeight={7}
                orient="auto-start-reverse"
              >
                <path
                  d="M0,0 L10,5 L0,10 z"
                  className={
                    kind === "broken"
                      ? "fill-destructive"
                      : "fill-muted-foreground"
                  }
                />
              </marker>
            ))}
          </defs>
          {layout.edges.map((edge) => (
            <Edge
              key={`${edge.kind}-${edge.from}-${edge.to}`}
              edge={edge}
              arrow={arrow}
            />
          ))}
          {layout.nodes.map((node) => (
            <Node
              key={node.item.id}
              node={node}
              path={openPath(index, node.item)}
              onOpen={navigate}
            />
          ))}
        </svg>
      </figure>
      {listLinks && graph.edges.length > 0 && (
        <div>
          <DisclosureButton
            expanded={wordsOpen}
            onToggle={() => setWordsOpen(!wordsOpen)}
          >
            Links in words ({graph.edges.length}
            {broken.length > 0 && `, ${broken.length} broken`})
          </DisclosureButton>
          {wordsOpen && (
            <ul aria-label="Links" className="mt-2 space-y-1 text-sm">
              {graph.edges.map((edge) => (
                <li
                  key={`${edge.kind}-${edge.from}-${edge.to}`}
                  className={
                    edge.broken
                      ? "text-destructive-muted-foreground"
                      : "text-foreground"
                  }
                >
                  {edgeWords(edge, items)}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
