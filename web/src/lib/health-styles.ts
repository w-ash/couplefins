import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  type LucideIcon,
} from "lucide-react";

export interface HealthStyle {
  color: string;
  barColor: string;
  label: string;
  iconColor: string;
  icon: LucideIcon | null;
}

const HEALTH_STYLES: Record<string, HealthStyle> = {
  on_track: {
    color: "text-positive",
    barColor: "bg-primary",
    label: "On track",
    iconColor: "text-positive",
    icon: CheckCircle2,
  },
  near_limit: {
    color: "text-warning-muted-foreground",
    barColor: "bg-warning",
    label: "Near limit",
    iconColor: "text-warning",
    icon: AlertCircle,
  },
  over_budget: {
    color: "text-destructive-muted-foreground",
    barColor: "bg-destructive",
    label: "Over budget",
    iconColor: "text-destructive",
    icon: AlertTriangle,
  },
};

const DEFAULT_HEALTH: HealthStyle = {
  color: "text-muted-foreground",
  barColor: "bg-muted",
  label: "",
  iconColor: "",
  icon: null,
};

export function getHealthStyle(health: string | null): HealthStyle {
  return health ? (HEALTH_STYLES[health] ?? DEFAULT_HEALTH) : DEFAULT_HEALTH;
}
