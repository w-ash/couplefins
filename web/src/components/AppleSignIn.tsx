import { useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import {
  getGetMeQueryKey,
  useGetMe,
  useListAuthProviders,
  useStartAppleLink,
  useUnlinkAppleId,
} from "@/api/generated/auth/auth";
import { Button } from "./Button";
import { Field, FormError } from "./form";
import { InlineError } from "./InlineError";
import { InlineSuccess } from "./InlineSuccess";
import { PasswordInput } from "./PasswordInput";

const OUTCOMES = [
  "linked",
  "taken",
  "failed",
  "not_linked",
  "cancelled",
] as const;

/** The `?apple=` outcome the server's Apple callback redirects back with. */
export type AppleOutcome = (typeof OUTCOMES)[number];

function isOutcome(value: string): value is AppleOutcome {
  return (OUTCOMES as readonly string[]).includes(value);
}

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
    return isOutcome(value) ? value : null;
  });
  return outcome;
}

export function useAppleEnabled(): boolean {
  const providers = useListAuthProviders();
  return providers.data?.apple === true;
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
  const linked = me.data?.apple_linked;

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
      <FormError
        error={unlink.error}
        fallback="Could not unlink your Apple ID"
      />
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
        <LinkAppleId />
      )}
    </div>
  );
}

/**
 * Linking adds a way to sign in, so it asks for the password first. The server
 * answers Apple's URL, and the window then goes there.
 */
function LinkAppleId() {
  const [password, setPassword] = useState("");
  const start = useStartAppleLink({
    mutation: { onSuccess: ({ url }) => window.location.assign(url) },
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (password) start.mutate({ data: { current_password: password } });
  }

  return (
    <form onSubmit={handleSubmit} className="max-w-xs space-y-3">
      <Field label="Your password">
        <PasswordInput
          autoComplete="current-password"
          value={password}
          onChange={setPassword}
          disabled={start.isPending || start.isSuccess}
        />
      </Field>
      <FormError error={start.error} fallback="Could not start linking" />
      <Button
        type="submit"
        variant="secondary"
        fullWidth
        disabled={!password}
        loading={start.isPending || start.isSuccess}
        loadingText="Opening Apple..."
      >
        Link Apple ID
      </Button>
    </form>
  );
}
