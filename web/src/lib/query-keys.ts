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
  | "home";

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

/** The queries each entity's change makes stale. Home queries match by path instead. */
const KEYS: Record<Exclude<Entity, "home">, QueryKey[]> = {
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
 * Every query a home change makes stale starts with one of these paths: the Home
 * reads, record histories included, and the plan figures, which count open items.
 */
const HOME_PATHS = ["/api/v1/home", "/api/v1/ownership/"];

/**
 * What a home write touched: its record kinds and record ids. Both empty when the
 * write had no change rows. The sync below does not narrow by them: every home event
 * refreshes all Home and Ownership reads.
 */
export type HomeTouched = { kinds: string[]; ids: string[] };

function isHomeQuery(query: Query): boolean {
  const first = query.queryKey[0];
  const path = typeof first === "string" ? first : "";
  return HOME_PATHS.some((prefix) => path.startsWith(prefix));
}

/** Every entity a change event can name. */
export const ALL_ENTITIES: readonly Entity[] = [
  ...(Object.keys(KEYS) as Exclude<Entity, "home">[]),
  "home",
];

function isEntity(name: string): name is Entity {
  return name === "home" || Object.hasOwn(KEYS, name);
}

/**
 * Mark stale every query a change to `entity` affects. Ignore an unknown name.
 * Every home event refetches all home and ownership reads, whatever it names.
 * Resolves when the active queries have refetched.
 */
export async function invalidateEntity(
  client: QueryClient,
  entity: string,
): Promise<void> {
  if (!isEntity(entity)) return;
  if (entity === "home") {
    return client.invalidateQueries({ predicate: isHomeQuery });
  }
  await Promise.all(
    KEYS[entity].map((queryKey) => client.invalidateQueries({ queryKey })),
  );
}

/**
 * Returns a function that refetches every query a write to `entity` changes. Its
 * promise resolves when the refetch has landed.
 */
export function useInvalidate(entity: Entity): () => Promise<void> {
  const client = useQueryClient();
  return useCallback(() => invalidateEntity(client, entity), [client, entity]);
}

/**
 * Mutation options that refetch `entity`'s queries and call `onDone` when the
 * refetch has landed. The mutation stays pending until then.
 */
export function useSaved(entity: Entity, onDone?: () => void) {
  const invalidate = useInvalidate(entity);
  return {
    mutation: {
      onSuccess: async () => {
        await invalidate();
        onDone?.();
      },
    },
  };
}
