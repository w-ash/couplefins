import { Plus } from "lucide-react";
import {
  type FormEvent,
  type KeyboardEvent,
  useMemo,
  useRef,
  useState,
} from "react";
import { Link } from "react-router";
import { useGetBudgets } from "@/api/generated/budgets/budgets";
import {
  useDeleteCategoryGroup,
  useGetCategoryGroups,
  useGetUnmappedCategories,
  usePostCategoryGroup,
  usePutCategoryGroup,
} from "@/api/generated/category-groups/category-groups";
import type {
  BudgetResponse,
  CategoryGroupResponse,
  CategoryGroupResponseKind,
  UpdateCategoryGroupRequest,
} from "@/api/generated/model";
import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { Combobox } from "@/components/Combobox";
import { Dialog, DialogForm } from "@/components/Dialog";
import { ExpandChevron } from "@/components/ExpandChevron";
import { Field, FormError } from "@/components/form";
import {
  GroupKindPill,
  NON_SPENDING_CAPTION,
} from "@/components/GroupKindPill";
import { bothQueries, Loaded } from "@/components/Page";
import { SectionEmpty } from "@/components/Section";
import { SegmentedControl } from "@/components/SegmentedControl";
import { UnmappedCategoriesWarning } from "@/components/UnmappedCategoriesWarning";
import { useGroupOptions } from "@/lib/categories";
import { getCategoryGroupIcon, ICON_OPTIONS } from "@/lib/category-icons";
import { cn } from "@/lib/cn";
import { formatCurrency } from "@/lib/format";
import {
  baseInputClass,
  inputSurfaceClass,
  textLinkClass,
} from "@/lib/input-styles";
import { useSaved } from "@/lib/query-keys";

const KIND_OPTIONS: Array<{ value: CategoryGroupResponseKind; label: string }> =
  [
    { value: "expense", label: "Spending" },
    { value: "transfer", label: "Transfer" },
    { value: "income", label: "Income" },
  ];

function IconPicker({
  open,
  onClose,
  currentIcon,
  onSelect,
}: {
  open: boolean;
  onClose: () => void;
  currentIcon: string | null;
  onSelect: (icon: string) => void;
}) {
  return (
    <Dialog open={open} onClose={onClose} title="Choose an icon" size="sm">
      <div className="grid grid-cols-5 gap-1">
        {ICON_OPTIONS.map(({ name, Icon }) => (
          <button
            key={name}
            type="button"
            onClick={() => {
              onSelect(name);
              onClose();
            }}
            className={cn(
              "rounded-md p-2.5 transition-colors",
              name === currentIcon
                ? "bg-accent text-accent-foreground"
                : "text-muted-foreground hover:bg-muted hover:text-foreground",
            )}
            aria-label={name}
          >
            <Icon className="mx-auto size-5" />
          </button>
        ))}
      </div>
    </Dialog>
  );
}

/** Removing a group: its categories move to another group first, and its budgets go with it. */
function DeleteGroupForm({
  group,
  allGroups,
  onDone,
}: {
  group: CategoryGroupResponse;
  allGroups: CategoryGroupResponse[];
  onDone: () => void;
}) {
  const [moveTo, setMoveTo] = useState("");
  const moveOptions = useGroupOptions(
    useMemo(
      () => allGroups.filter((g) => g.id !== group.id),
      [allGroups, group.id],
    ),
  );
  const { data: budgets = [] } = useGetBudgets();
  const latestBudget = budgets
    .filter((b) => b.group_id === group.id)
    .reduce<BudgetResponse | null>(
      (latest, b) =>
        !latest ||
        b.year > latest.year ||
        (b.year === latest.year && b.month > latest.month)
          ? b
          : latest,
      null,
    );
  const mutation = useDeleteCategoryGroup(useSaved("category_groups", onDone));
  const count = group.categories.length;

  return (
    <DialogForm
      onSubmit={() =>
        mutation.mutate({
          groupId: group.id,
          params: moveTo ? { move_categories_to: moveTo } : undefined,
        })
      }
      canSave={count === 0 || moveTo !== ""}
      mutation={mutation}
      errorFallback="Could not remove the group"
      submitLabel={count > 0 ? "Move & Remove" : "Remove Group"}
      tone="destructive"
      onCancel={onDone}
    >
      <div className="space-y-1 text-sm text-muted-foreground">
        {count > 0 && (
          <p>
            {count} {count === 1 ? "category" : "categories"} will need a new
            home.
          </p>
        )}
        {latestBudget && (
          <p>
            The {formatCurrency(latestBudget.monthly_amount)}/mo budget will
            also be removed.
          </p>
        )}
        {count === 0 && !latestBudget && <p>This group is empty.</p>}
      </div>
      {count > 0 && (
        <Field label="Move to">
          <Combobox
            mode="single"
            options={moveOptions}
            value={moveTo}
            onChange={(v) => setMoveTo(v as string)}
            placeholder="Select a group..."
            allowCreate={false}
          />
        </Field>
      )}
    </DialogForm>
  );
}

function GroupCard({
  group,
  allGroups,
}: {
  group: CategoryGroupResponse;
  allGroups: CategoryGroupResponse[];
}) {
  const [expanded, setExpanded] = useState(false);
  const [editing, setEditing] = useState(false);
  const [editName, setEditName] = useState(group.name);
  const [deleting, setDeleting] = useState(false);
  const [iconPickerOpen, setIconPickerOpen] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const updateMutation = usePutCategoryGroup(
    useSaved("category_groups", () => setEditing(false)),
  );

  function update(patch: Partial<UpdateCategoryGroupRequest>) {
    const { name, icon, kind } = group;
    updateMutation.mutate({
      groupId: group.id,
      data: { name, icon, kind, ...patch },
    });
  }

  function startEditing() {
    setEditing(true);
    setEditName(group.name);
    requestAnimationFrame(() => inputRef.current?.select());
  }

  function cancelEditing() {
    setEditing(false);
    setEditName(group.name);
  }

  function saveRename() {
    const trimmed = editName.trim();
    if (trimmed && trimmed !== group.name) update({ name: trimmed });
    else cancelEditing();
  }

  function handleRenameKeyDown(e: KeyboardEvent) {
    if (e.key === "Enter") saveRename();
    if (e.key === "Escape") cancelEditing();
  }

  const GroupIcon = getCategoryGroupIcon(group.icon);

  return (
    <>
      <Card padding="none">
        <div className="flex min-h-13 items-center gap-3 px-4 py-1">
          {editing ? (
            <>
              <ExpandChevron expanded={expanded} />
              <input
                ref={inputRef}
                value={editName}
                onChange={(e) => setEditName(e.target.value)}
                onBlur={saveRename}
                onKeyDown={handleRenameKeyDown}
                onClick={(e) => e.stopPropagation()}
                aria-label="Group name"
                className={cn(
                  inputSurfaceClass,
                  "min-w-0 flex-1 px-2.5 py-1 font-medium",
                )}
              />
              <span className="text-xs text-muted-foreground tabular-nums">
                {group.categories.length}
              </span>
            </>
          ) : (
            <button
              type="button"
              aria-expanded={expanded}
              onClick={() => setExpanded(!expanded)}
              className="flex min-h-11 min-w-0 flex-1 items-center gap-2 text-left"
            >
              <ExpandChevron expanded={expanded} />
              <GroupIcon className="size-4 shrink-0 text-muted-foreground" />
              <span className="truncate font-medium text-sm text-foreground">
                {group.name}
              </span>
              <span className="text-xs text-muted-foreground tabular-nums">
                {group.categories.length}
              </span>
              {group.kind !== "expense" && <GroupKindPill kind={group.kind} />}
            </button>
          )}
        </div>

        <div
          className="grid transition-[grid-template-rows] duration-200"
          style={{ gridTemplateRows: expanded ? "1fr" : "0fr" }}
        >
          <div className="overflow-hidden">
            {group.categories.length > 0 ? (
              <ul className="border-t border-border-muted px-4 py-3">
                {group.categories.map((cat) => (
                  <li key={cat.name} className="py-1">
                    <span className="text-sm text-muted-foreground">
                      {cat.name}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="border-t border-border-muted px-4 py-3 text-sm text-muted-foreground">
                No categories assigned yet.
              </p>
            )}

            <div className="flex flex-col gap-1.5 border-t border-border-muted px-4 py-3">
              <div className="flex items-center gap-3">
                <span className="text-xs text-muted-foreground">Counts as</span>
                <SegmentedControl<CategoryGroupResponseKind>
                  options={KIND_OPTIONS}
                  value={group.kind}
                  onChange={(kind) => update({ kind })}
                  size="sm"
                />
              </div>
              {group.kind !== "expense" && (
                <p className="text-xs text-muted-foreground">
                  {NON_SPENDING_CAPTION}
                </p>
              )}
              <FormError
                error={updateMutation.error}
                fallback="Couldn't update this group"
              />
            </div>

            <div className="flex flex-wrap items-center gap-x-4 border-t border-border-muted px-4 py-1 *:min-h-11">
              {editing ? (
                <>
                  <Button variant="quiet" tone="primary" onClick={saveRename}>
                    Save
                  </Button>
                  <Button variant="quiet" onClick={cancelEditing}>
                    Cancel
                  </Button>
                </>
              ) : (
                <>
                  <Button
                    variant="quiet"
                    onClick={() => setIconPickerOpen(true)}
                  >
                    Change Icon
                  </Button>
                  <Button variant="quiet" onClick={startEditing}>
                    Rename
                  </Button>
                  <Button
                    variant="quiet"
                    tone="destructive"
                    onClick={() => setDeleting(true)}
                  >
                    Delete Group
                  </Button>
                </>
              )}
            </div>
          </div>
        </div>
      </Card>

      <IconPicker
        open={iconPickerOpen}
        onClose={() => setIconPickerOpen(false)}
        currentIcon={group.icon}
        onSelect={(icon) => update({ icon })}
      />

      <Dialog
        open={deleting}
        onClose={() => setDeleting(false)}
        title={`Remove “${group.name}”?`}
        size="sm"
      >
        <DeleteGroupForm
          group={group}
          allGroups={allGroups}
          onDone={() => setDeleting(false)}
        />
      </Dialog>
    </>
  );
}

// -- Add group input --

function AddGroupForm() {
  const [name, setName] = useState("");
  const [kind, setKind] = useState<CategoryGroupResponseKind>("expense");

  const createMutation = usePostCategoryGroup(
    useSaved("category_groups", () => {
      setName("");
      setKind("expense");
    }),
  );

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const trimmed = name.trim();
    if (trimmed) createMutation.mutate({ data: { name: trimmed, kind } });
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-wrap items-center gap-2">
      <input
        value={name}
        onChange={(e) => setName(e.target.value)}
        placeholder="New group name..."
        aria-label="New group name"
        className={cn("min-w-48 flex-1", baseInputClass)}
      />
      <SegmentedControl<CategoryGroupResponseKind>
        options={KIND_OPTIONS}
        value={kind}
        onChange={setKind}
        size="sm"
      />
      <Button
        type="submit"
        size="sm"
        disabled={!name.trim()}
        loading={createMutation.isPending}
        icon={<Plus className="size-4" />}
      >
        Add Group
      </Button>
    </form>
  );
}

// -- Main editor --

export function CategoryMappingEditor() {
  const query = bothQueries(useGetCategoryGroups(), useGetUnmappedCategories());
  return (
    <Loaded
      query={query}
      label="Loading categories..."
      errorFallback="Failed to load categories."
    >
      {([groups, unmapped]) => <Groups groups={groups} unmapped={unmapped} />}
    </Loaded>
  );
}

function Groups({
  groups,
  unmapped,
}: {
  groups: CategoryGroupResponse[];
  unmapped: string[];
}) {
  if (groups.length === 0 && unmapped.length === 0) {
    return (
      <div className="space-y-4">
        <SectionEmpty>
          No categories yet.{" "}
          <Link to="/upload" className={textLinkClass}>
            Upload a CSV
          </Link>{" "}
          to get started.
        </SectionEmpty>
        <AddGroupForm />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {unmapped.length > 0 && (
        <UnmappedCategoriesWarning categories={unmapped} />
      )}

      <div className="space-y-2">
        {groups.map((group) => (
          <GroupCard key={group.id} group={group} allGroups={groups} />
        ))}
      </div>

      <AddGroupForm />
    </div>
  );
}
