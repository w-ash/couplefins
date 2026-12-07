import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { errorMessage } from "@/api/client";
import {
  getGetMeQueryKey,
  getStartAppleLinkUrl,
  useGetMe,
  useListAuthProviders,
  useUnlinkAppleId,
} from "@/api/generated/auth/auth";
import { Button } from "./Button";
import { InlineError } from "./InlineError";
import { InlineSuccess } from "./InlineSuccess";

/** The `?apple=` outcome the server's Apple callback redirects back with. */
export type AppleOutcome =
  | "linked"
  | "taken"
  | "failed"
  | "not_linked"
  | "cancelled";

const OUTCOMES: ReadonlySet<string> = new Set([
  "linked",
  "taken",
  "failed",
  "not_linked",
  "cancelled",
]);

/**
 * Read the `?apple=` outcome once, then drop it from the address bar so a
 * reload does not show the message again.
 */
export function useAppleOutcome(): AppleOutcome | null {
  const [outcome] = useState<AppleOutcome | null>(() => {
    const url = new URL(window.location.href);
    const value = url.searchParams.get("apple");
    if (value === null) return null;
    url.searchParams.delete("apple");
    window.history.replaceState(window.history.state, "", url);
    return OUTCOMES.has(value) ? (value as AppleOutcome) : null;
  });
  return outcome;
}

export function useAppleEnabled(): boolean {
  const providers = useListAuthProviders();
  return providers.data?.status === 200 && providers.data.data.apple;
}

/**
 * A full-page navigation into the server's Apple flow, which redirects to
 * Apple. Not a fetch: Apple's page must load in the window.
 */
export function AppleButton({
  href,
  children,
}: {
  href: string;
  children: React.ReactNode;
}) {
  const [leaving, setLeaving] = useState(false);
  return (
    <Button
      variant="secondary"
      fullWidth
      loading={leaving}
      loadingText="Opening Apple..."
      onClick={() => {
        setLeaving(true);
        window.location.assign(href);
      }}
    >
      {children}
    </Button>
  );
}

const LINK_MESSAGES: Partial<Record<AppleOutcome, string>> = {
  taken: "That Apple ID is already linked to your partner.",
  failed: "Apple sign-in didn't work. Try again.",
};

/** Link or unlink the logged-in person's Apple ID. */
export function AppleIdSettings() {
  const outcome = useAppleOutcome();
  const queryClient = useQueryClient();
  const me = useGetMe();
  const linked = me.data?.status === 200 && me.data.data.apple_linked;

  const unlink = useUnlinkAppleId({
    mutation: {
      onSuccess: () =>
        queryClient.invalidateQueries({ queryKey: getGetMeQueryKey() }),
    },
  });

  const outcomeError = outcome ? LINK_MESSAGES[outcome] : undefined;

  return (
    <div className="space-y-3">
      <p className="text-sm text-muted-foreground">
        {linked
          ? "Your Apple ID is linked. You can sign in with Apple instead of your password."
          : "Link your Apple ID to sign in with Face ID or Touch ID instead of your password."}
      </p>
      {outcome === "linked" && linked && (
        <InlineSuccess>Apple ID linked.</InlineSuccess>
      )}
      {outcomeError && <InlineError>{outcomeError}</InlineError>}
      {unlink.isError && (
        <InlineError>
          {errorMessage(unlink.error, "Could not unlink your Apple ID")}
        </InlineError>
      )}
      {linked ? (
        <Button
          variant="secondary"
          onClick={() => unlink.mutate()}
          loading={unlink.isPending}
          loadingText="Unlinking..."
        >
          Unlink Apple ID
        </Button>
      ) : (
        <div className="max-w-xs">
          <AppleButton href={getStartAppleLinkUrl()}>Link Apple ID</AppleButton>
        </div>
      )}
    </div>
  );
}
