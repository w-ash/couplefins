import { type FormEvent, useEffect, useRef, useState } from "react";
import { useSetInitialPassword } from "@/api/generated/auth/auth";
import type { AuthPersonResponse } from "@/api/generated/model";
import { Button } from "@/components/Button";
import { CoupleFinsLogo } from "@/components/CoupleFinsLogo";
import { FormError, NewPasswordFields } from "@/components/form";
import { PersonPicker, SelectedPersonBadge } from "@/components/PersonPicker";
import { ThemeToggle } from "@/components/ThemeToggle";
import { useIdentityStore } from "@/lib/identity";
import { getPasswordErrors } from "@/lib/password";

export function SetInitialPasswordPage({
  persons,
  onSuccess,
}: {
  persons: AuthPersonResponse[];
  onSuccess: () => void;
}) {
  const needsPassword = persons.filter((p) => !p.has_password);
  const [selectedName, setSelectedName] = useState<string | null>(null);
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const passwordRef = useRef<HTMLInputElement>(null);

  const mutation = useSetInitialPassword({
    mutation: {
      onSuccess: (response) => {
        const person = response as { id: string; name: string };
        useIdentityStore.getState().setFromAuthResponse(person);
        onSuccess();
      },
    },
  });

  useEffect(() => {
    if (selectedName) {
      passwordRef.current?.focus();
    }
  }, [selectedName]);

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!selectedName || !password || password !== confirmPassword) return;
    mutation.mutate({ data: { name: selectedName, new_password: password } });
  }

  function handleBack() {
    setSelectedName(null);
    setPassword("");
    setConfirmPassword("");
    mutation.reset();
  }

  const { isValid } = getPasswordErrors(password, confirmPassword);
  const canSubmit = isValid && !mutation.isPending;

  const selectedIndex = persons.findIndex((p) => p.name === selectedName);

  return (
    <div className="min-h-screen bg-background">
      <div className="flex justify-end px-6 pt-4">
        <ThemeToggle />
      </div>
      <div className="mx-auto max-w-md px-6 py-12">
        <div className="mb-8 text-center">
          <div className="mb-4 inline-flex items-center justify-center rounded-full bg-primary-muted p-3">
            <CoupleFinsLogo className="size-6 text-primary" />
          </div>
          <h1 className="font-semibold text-2xl text-foreground">
            Set Your Password
          </h1>
          <p className="mt-2 text-sm text-muted-foreground">
            {selectedName
              ? `Create a password for ${selectedName}`
              : "Choose your name to set a password"}
          </p>
        </div>

        {!selectedName ? (
          <PersonPicker persons={needsPassword} onSelect={setSelectedName} />
        ) : (
          <form onSubmit={handleSubmit} className="step-enter space-y-5">
            <SelectedPersonBadge name={selectedName} index={selectedIndex} />

            <NewPasswordFields
              ref={passwordRef}
              label="Password"
              password={password}
              confirm={confirmPassword}
              onPassword={setPassword}
              onConfirm={setConfirmPassword}
              disabled={mutation.isPending}
            />
            <FormError
              error={mutation.error}
              fallback="Failed to set password"
            />

            <Button
              type="submit"
              disabled={!canSubmit}
              loading={mutation.isPending}
              loadingText="Setting password..."
              fullWidth
            >
              Set Password
            </Button>

            {needsPassword.length > 1 && (
              <Button variant="quiet" onClick={handleBack} fullWidth>
                Not {selectedName}?
              </Button>
            )}
          </form>
        )}
      </div>
    </div>
  );
}
