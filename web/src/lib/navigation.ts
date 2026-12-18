import type { LucideIcon } from "lucide-react";
import {
  ArrowLeftRight,
  Bot,
  HandCoins,
  House,
  LayoutDashboard,
  ListChecks,
  MapPin,
  MessageCircle,
  PieChart,
  Settings,
  TrendingUp,
  Upload,
  Users,
} from "lucide-react";

export interface NavRoute {
  to: string;
  label: string;
  /** The label under a phone tab, where the full one does not fit. */
  shortLabel?: string;
  icon: LucideIcon;
}

export interface NavTier {
  label: string;
  routes: NavRoute[];
}

/** The root of every Home page. */
export const HOME_ROOT = "/home";

export const MONEY: NavTier = {
  label: "Money",
  routes: [
    { to: "/", label: "Dashboard", icon: LayoutDashboard },
    {
      to: "/transactions",
      label: "Transactions",
      shortLabel: "Txns",
      icon: ArrowLeftRight,
    },
    {
      to: "/settle",
      label: "Settle Up",
      shortLabel: "Settle",
      icon: HandCoins,
    },
    { to: "/budget", label: "Budget", icon: PieChart },
    { to: "/insights", label: "Insights", icon: TrendingUp },
    { to: "/ownership", label: "Ownership", icon: House },
    { to: "/upload", label: "Upload", icon: Upload },
  ],
};

export const HOME: NavTier = {
  label: "Home",
  routes: [
    { to: HOME_ROOT, label: "Overview", icon: ListChecks },
    {
      to: `${HOME_ROOT}/review`,
      label: "Agent changes",
      shortLabel: "Changes",
      icon: Bot,
    },
    {
      to: `${HOME_ROOT}/records`,
      label: "People and firms",
      shortLabel: "People",
      icon: Users,
    },
    { to: `${HOME_ROOT}/places`, label: "Places", icon: MapPin },
  ],
};

export const TIERS: NavTier[] = [MONEY, HOME];

/** Settings is in neither tier: it sits at the foot of the menu. */
export const SETTINGS_ROUTE: NavRoute = {
  to: "/settings",
  label: "Settings",
  icon: Settings,
};

/** Chat nav — only shown when chat is available. */
export const CHAT_ROUTE: NavRoute = {
  to: "/ask",
  label: "Ask",
  icon: MessageCircle,
};

/**
 * Whether `pathname` is the page at `to` or a page under it. The root holds only
 * itself. Case is ignored, as the router ignores it.
 */
function isUnder(pathname: string, to: string): boolean {
  const path = pathname.toLowerCase();
  if (to === "/") return path === "/";
  return path === to || path.startsWith(`${to}/`);
}

/** The tier whose pages hold `pathname`, or undefined for a page in neither (Settings, Ask). */
export function tierOf(pathname: string): NavTier | undefined {
  return TIERS.find((tier) => tier.routes.some((r) => isUnder(pathname, r.to)));
}

const TIER_KEY = "couplefins:tier";

/** The tier of the last page shown in this tab that was in one; Money before any. */
export function lastTier(): NavTier {
  try {
    const label = sessionStorage.getItem(TIER_KEY);
    return TIERS.find((tier) => tier.label === label) ?? MONEY;
  } catch {
    return MONEY;
  }
}

/** Keep `tier` as the one a page in neither tier shows. */
export function rememberTier(tier: NavTier): void {
  try {
    sessionStorage.setItem(TIER_KEY, tier.label);
  } catch {
    // Storage unavailable: a page in neither tier shows Money.
  }
}

/** The route in `routes` that holds `pathname`, the most specific when several do. */
export function currentRoute(
  routes: NavRoute[],
  pathname: string,
): NavRoute | undefined {
  let best: NavRoute | undefined;
  for (const route of routes) {
    if (
      isUnder(pathname, route.to) &&
      route.to.length > (best?.to.length ?? -1)
    )
      best = route;
  }
  return best;
}
