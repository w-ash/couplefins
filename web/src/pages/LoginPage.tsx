import { useEffect, useRef, useState } from "react";
import { getStartAppleLoginUrl, useLogin } from "@/api/generated/auth/auth";
import type { AuthPersonResponse } from "@/api/generated/model";
import {
  AppleButton,
  type AppleOutcome,
  useAppleEnabled,
  useAppleOutcome,
} from "@/components/AppleSignIn";
import { AuthShell } from "@/components/AuthShell";
import { Button } from "@/components/Button";
import { Field, FormError } from "@/components/form";
import { InlineError } from "@/components/InlineError";
import { PasswordInput } from "@/components/PasswordInput";
import { PersonForm, PersonPicker } from "@/components/PersonPicker";
import { signedIn } from "@/lib/identity";

const APPLE_MESSAGES: Partial<Record<AppleOutcome, string>> = {
  not_linked:
    "That Apple ID isn't linked yet. Log in with your password, then link it in Settings, under Security.",
  failed: "Apple sign-in didn't work. Try again.",
};

export function LoginPage({
  persons,
  onSuccess,
}: {
  persons: AuthPersonResponse[];
  onSuccess: () => void;
}) {
  const [selectedName, setSelectedName] = useState<string | null>(null);
  const [password, setPassword] = useState("");
  const appleEnabled = useAppleEnabled();
  const appleOutcome = useAppleOutcome();
  const appleMessage = appleOutcome && APPLE_MESSAGES[appleOutcome];
  const mutation = useLogin(signedIn(onSuccess));
  // The field is disabled while the login runs, which drops its focus; a refused
  // password puts focus back for another try.
  const passwordInput = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (mutation.isError) passwordInput.current?.focus();
  }, [mutation.isError]);

  function back() {
    setSelectedName(null);
    setPassword("");
    mutation.reset();
  }

  return (
    <AuthShell
      title={selectedName ? `Log in as ${selectedName}` : "Welcome back"}
      subtitle={
        selectedName
          ? "Enter your password to continue"
          : "Choose your name to log in"
      }
    >
      {!selectedName ? (
        <div className="space-y-6">
          <PersonPicker persons={persons} onSelect={setSelectedName} />
          {appleMessage && (
            <div aria-live="polite">
              <InlineError>{appleMessage}</InlineError>
            </div>
          )}
          {appleEnabled && (
            <>
              <div className="flex items-center gap-3 text-muted-foreground text-xs">
                <hr className="flex-1 border-border" />
                or
                <hr className="flex-1 border-border" />
              </div>
              <AppleButton href={getStartAppleLoginUrl()}>
                Sign in with Apple
              </AppleButton>
            </>
          )}
        </div>
      ) : (
        <PersonForm
          name={selectedName}
          index={persons.findIndex((p) => p.name === selectedName)}
          onSubmit={() =>
            password &&
            mutation.mutate({ data: { name: selectedName, password } })
          }
          onBack={back}
        >
          <Field label="Password">
            <PasswordInput
              ref={passwordInput}
              autoComplete="current-password"
              value={password}
              onChange={setPassword}
              disabled={mutation.isPending}
            />
          </Field>
          <FormError error={mutation.error} fallback="Login failed" />
          <Button
            type="submit"
            disabled={!password}
            loading={mutation.isPending}
            loadingText="Logging in..."
            fullWidth
          >
            Log In
          </Button>
        </PersonForm>
      )}
    </AuthShell>
  );
}
