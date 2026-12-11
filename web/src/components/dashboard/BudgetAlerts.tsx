import { Link } from "react-router";
import type { BudgetAlertResponse } from "@/api/generated/model";
import { ProgressBar } from "@/components/ProgressBar";
import { Section } from "@/components/Section";
import { cn } from "@/lib/cn";
import { formatCurrency } from "@/lib/format";
import { getHealthStyle } from "@/lib/health-styles";
import { textLinkClass } from "@/lib/input-styles";

/** My budget groups near or over their limit; nothing when there are none. */
export function BudgetAlerts({ alerts }: { alerts: BudgetAlertResponse[] }) {
  if (alerts.length === 0) return null;
  return (
    <Section
      title="Budget alerts"
      action={
        <Link
          to="/budget?scope=personal"
          className={cn(textLinkClass, "text-sm")}
        >
          View Budget
        </Link>
      }
    >
      <div className="space-y-3">
        {alerts.map((alert) => {
          const pct =
            alert.monthly_budget > 0
              ? Math.min(
                  (alert.monthly_spent / alert.monthly_budget) * 100,
                  100,
                )
              : 100;
          const style = getHealthStyle(alert.health);
          const Icon = style.icon;
          return (
            <div key={alert.group_id}>
              <div className="mb-1 flex items-center justify-between text-sm">
                <span className="flex items-center gap-1.5 font-medium text-foreground">
                  {Icon && <Icon className={cn("size-3.5", style.color)} />}
                  {alert.group_name}
                </span>
                <span className={cn("tabular-nums", style.color)}>
                  {formatCurrency(alert.monthly_spent)} /{" "}
                  {formatCurrency(alert.monthly_budget)}
                </span>
              </div>
              <ProgressBar pct={pct} barColor={style.barColor} />
            </div>
          );
        })}
      </div>
    </Section>
  );
}
