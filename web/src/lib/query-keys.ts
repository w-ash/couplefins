import {
  type Query,
  type QueryClient,
  type QueryKey,
  useQueryClient,
} from "@tanstack/react-query";
import { useCallback } from "react";
import {
  getGetBudgetOverviewQueryKey,
  getGetBudgetsQueryKey,
} from "@/api/generated/budgets/budgets";
import {
  getGetCategoryGroupsQueryKey,
  getGetUnmappedCategoriesQueryKey,
} from "@/api/generated/category-groups/category-groups";
import { getGetDashboardQueryKey } from "@/api/generated/dashboard/dashboard";
import {
  getGetCoOwnedAssetQueryKey,
  getGetHouseQueryKey,
  getListLoansQueryKey,
  getListManualEntriesQueryKey,
  getListObligationsQueryKey,
} from "@/api/generated/house/house";
import { getGetSpendingTrendsQueryKey } from "@/api/generated/insights/insights";
import { getGetReconciliationQueryKey } from "@/api/generated/reconciliation/reconciliation";
import { getGetAccountsQueryKey } from "@/api/generated/settings/settings";
import {
  getGetSettlementCandidatesQueryKey,
  getGetSettleUpDataQueryKey,
} from "@/api/generated/settlements/settlements";
import {
  getGetTokensQueryKey,
  getGetTokenWarningsQueryKey,
} from "@/api/generated/tokens/tokens";
import { getGetTagsQueryKey } from "@/api/generated/transactions/transactions";
import { getUploadHistoryQueryKey } from "@/api/generated/uploads/uploads";

/** A kind of data a write changes. The names match the server's SSE events. */
export type Entity =
  | "settlements"
  | "transactions"
  | "accounts"
  | "house"
  | "uploads"
  | "reconciliation"
  | "budgets"
  | "tokens"
  | "category_groups"
  | "work";

const TRANSACTIONS = [
  getGetReconciliationQueryKey(),
  getGetDashboardQueryKey(),
  getGetTagsQueryKey(),
  getGetBudgetOverviewQueryKey(),
  getGetSpendingTrendsQueryKey(),
];

const ACCOUNTS = [
  getGetAccountsQueryKey(),
  getGetReconciliationQueryKey(),
  getGetSettleUpDataQueryKey(),
  getGetHouseQueryKey(),
  getGetDashboardQueryKey(),
];

/** The queries each entity's change makes stale. Work queries match by path instead. */
const KEYS: Record<Exclude<Entity, "work">, QueryKey[]> = {
  settlements: [
    getGetSettleUpDataQueryKey(),
    getGetDashboardQueryKey(),
    getGetReconciliationQueryKey(),
    getGetBudgetOverviewQueryKey(),
    getGetSettlementCandidatesQueryKey(),
  ],
  transactions: TRANSACTIONS,
  // Mark or unmark moves rows in and out of settlement and budget.
  accounts: [...ACCOUNTS, ...TRANSACTIONS],
  house: [
    getGetHouseQueryKey(),
    getGetCoOwnedAssetQueryKey(),
    getListManualEntriesQueryKey(),
    getListLoansQueryKey(),
    getListObligationsQueryKey(),
    ...ACCOUNTS,
    getGetTagsQueryKey(),
  ],
  uploads: [
    getGetDashboardQueryKey(),
    getGetReconciliationQueryKey(),
    getGetBudgetOverviewQueryKey(),
    getGetBudgetsQueryKey(),
    getGetSpendingTrendsQueryKey(),
    getUploadHistoryQueryKey(),
    getGetUnmappedCategoriesQueryKey(),
  ],
  reconciliation: [
    getGetReconciliationQueryKey(),
    getGetSettleUpDataQueryKey(),
    getGetDashboardQueryKey(),
  ],
  budgets: [getGetBudgetOverviewQueryKey(), getGetBudgetsQueryKey()],
  tokens: [getGetTokensQueryKey(), getGetTokenWarningsQueryKey()],
  // A group's kind and a category's group feed the server-side spending and
  // settlement math, so every derived page refetches too.
  category_groups: [
    getGetCategoryGroupsQueryKey(),
    getGetUnmappedCategoriesQueryKey(),
    getGetReconciliationQueryKey(),
    getGetDashboardQueryKey(),
    getGetBudgetOverviewQueryKey(),
    getGetSpendingTrendsQueryKey(),
    getGetSettleUpDataQueryKey(),
  ],
};

/**
 * Every query a tracker change makes stale starts with one of these paths: the Work
 * reads, record histories included, and the plan figures, which count open items.
 */
const WORK_PATHS = ["/api/v1/work", "/api/v1/ownership/"];

function isWorkQuery(query: Query): boolean {
  const first = query.queryKey[0];
  return (
    typeof first === "string" &&
    WORK_PATHS.some((path) => first.startsWith(path))
  );
}

function isEntity(name: string): name is Entity {
  return name === "work" || Object.hasOwn(KEYS, name);
}

/** Mark stale every query a change to `entity` affects. Ignore an unknown name. */
export function invalidateEntity(client: QueryClient, entity: string): void {
  if (!isEntity(entity)) return;
  if (entity === "work") {
    client.invalidateQueries({ predicate: isWorkQuery });
    return;
  }
  for (const queryKey of KEYS[entity]) client.invalidateQueries({ queryKey });
}

/** Returns a function that refetches every query a write to `entity` changes. */
export function useInvalidate(entity: Entity): () => void {
  const client = useQueryClient();
  return useCallback(() => invalidateEntity(client, entity), [client, entity]);
}

/** Mutation options that refetch `entity`'s queries, then call `onDone`. */
export function useSaved(entity: Entity, onDone?: () => void) {
  const invalidate = useInvalidate(entity);
  return {
    mutation: {
      onSuccess: () => {
        invalidate();
        onDone?.();
      },
    },
  };
}
