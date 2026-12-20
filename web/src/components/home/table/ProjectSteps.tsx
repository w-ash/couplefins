import type { ComponentProps, ReactNode } from "react";
import type {
  ColumnOut,
  GroupOut,
  ListResponse,
  RowOut,
} from "@/api/generated/model";
import { NotLoaded } from "@/components/PageStates";
import { useHomeList } from "@/hooks/useHomeList";
import { LoadMore, useListOrder } from "./listParts";
import { AddRow, TableRow } from "./TableRow";
import type { Moves } from "./useMoves";
import type { Density } from "./useTableLayout";

/** How the table draws a row of its own or of a project's steps. */
export type RowPropsOf = (row: RowOut) => ComponentProps<typeof TableRow>;

interface StepsProps {
  /** The project's row, which the steps follow. */
  project: RowOut;
  columns: ColumnOut[];
  density: Density;
  rowProps: RowPropsOf;
  /** The project is dragged, and its steps go with it. */
  dimmed: boolean;
  onAdd?: (group: GroupOut) => void;
  moves: Moves;
}

/**
 * A project's steps under its row, in the columns of the projects' table: the groups
 * its work list sends unfolded, without their headers, and their Add row.
 */
export function ProjectSteps(props: StepsProps) {
  const list = useHomeList(
    "tasks",
    { project: props.project.id },
    { plain: true },
  );
  if (list.read) {
    return <LoadedSteps {...props} read={list.read} list={list} />;
  }
  return (
    <StepsLine columns={props.columns} under={props.project.id}>
      <NotLoaded inline error={list.error} onRetry={list.refetch} />
    </StepsLine>
  );
}

/** A row of the steps that holds no step, from the step marks' edge. */
function StepsLine({
  columns,
  under,
  children,
}: {
  columns: ColumnOut[];
  under: string;
  children: ReactNode;
}) {
  return (
    <tr data-under={under}>
      <td
        colSpan={columns.length}
        className="h-9 border-b border-border-muted pl-7.5"
      >
        {children}
      </td>
    </tr>
  );
}

const startsFolded = (group: GroupOut) => group.folded;

function LoadedSteps({
  project,
  read,
  list,
  columns,
  density,
  rowProps,
  dimmed,
  onAdd,
  moves,
}: StepsProps & {
  read: ListResponse;
  list: Pick<
    ReturnType<typeof useHomeList>,
    "loadMore" | "loadingMore" | "loadMoreError"
  >;
}) {
  const order = useListOrder(read, moves, {
    isFolded: startsFolded,
    project,
  });
  const under = project.id;
  return order.groups
    .filter(({ group }) => !group.folded)
    .map(({ group, rows, adds }) => [
      ...rows.map((row) => {
        const props = rowProps(row);
        return (
          <TableRow
            key={row.id}
            {...props}
            under={under}
            dimmed={dimmed || props.dimmed}
          />
        );
      }),
      adds
        ? onAdd && (
            <AddRow
              key={group.key}
              under={under}
              dimmed={dimmed}
              group={group}
              columns={columns}
              density={density}
              onAdd={onAdd}
            />
          )
        : read.next_cursor && (
            <StepsLine key={group.key} columns={columns} under={under}>
              <LoadMore
                loading={list.loadingMore}
                error={list.loadMoreError}
                onRetry={list.loadMore}
                onPress={list.loadMore}
              />
            </StepsLine>
          ),
    ]);
}
