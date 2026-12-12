import { setupServer } from "msw/node";
import { getBudgetsMock } from "@/api/generated/budgets/budgets.msw";
import { getCategoryGroupsMock } from "@/api/generated/category-groups/category-groups.msw";
import { getDashboardMock } from "@/api/generated/dashboard/dashboard.msw";
import { getHealthCheckMockHandler } from "@/api/generated/health/health.msw";
import { getHouseMock } from "@/api/generated/house/house.msw";
import { getInsightsMock } from "@/api/generated/insights/insights.msw";
import { getPersonsMock } from "@/api/generated/persons/persons.msw";
import { getReconciliationMock } from "@/api/generated/reconciliation/reconciliation.msw";
import { getSettlementsMock } from "@/api/generated/settlements/settlements.msw";
import {
  getGetTokenRolesMockHandler,
  getGetTokensMockHandler,
  getGetTokenWarningsMockHandler,
} from "@/api/generated/tokens/tokens.msw";
import { getTransactionsMock } from "@/api/generated/transactions/transactions.msw";
import { getUploadsMock } from "@/api/generated/uploads/uploads.msw";
import { getGetWorkSummaryMockHandler } from "@/api/generated/work/work.msw";

export const server = setupServer(
  getHealthCheckMockHandler({
    status: "ok",
    version: "1.1.0",
    schema_version: "0004",
    schema_current: "0004",
    schema_ok: true,
    database_host: "localhost",
    database_mode: "Local PostgreSQL",
    chat_available: false,
    tracker_open: true,
  }),
  ...getPersonsMock(),
  ...getUploadsMock(),
  ...getCategoryGroupsMock(),
  ...getReconciliationMock(),
  ...getDashboardMock(),
  ...getBudgetsMock(),
  ...getTransactionsMock(),
  ...getSettlementsMock(),
  ...getInsightsMock(),
  ...getHouseMock(),
  // No tokens by default, so the expiry banner stays out of unrelated tests.
  getGetTokensMockHandler([]),
  getGetTokenWarningsMockHandler([]),
  getGetTokenRolesMockHandler([]),
  // Nothing needs the reader by default, so Home's Work entry stays quiet.
  getGetWorkSummaryMockHandler({ needs_you: 0, lead: null }),
);
