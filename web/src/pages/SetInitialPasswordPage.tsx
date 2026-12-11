import { useState } from "react";
import { useSetInitialPassword } from "@/api/generated/auth/auth";
import type { AuthPersonResponse } from "@/api/generated/model";
import { AuthShell } from "@/components/AuthShell";
import { Button } from "@/components/Button";
import { FormError, NewPasswordFields } from "@/components/form";
import { PersonForm, PersonPicker } from "@/components/PersonPicker";
import { signedIn } from "@/lib/identity";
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
  const mutation = useSetInitialPassword(signedIn(onSuccess));
  const { isValid } = getPasswordErrors(password, confirmPassword);

  function back() {
    setSelectedName(null);
    setPassword("");
    setConfirmPassword("");
    mutation.reset();
  }

  return (
    <AuthShell
      title="Set Your Password"
      subtitle={
        selectedName
          ? `Create a password for ${selectedName}`
          : "Choose your name to set a password"
      }
    >
      {!selectedName ? (
        <PersonPicker persons={needsPassword} onSelect={setSelectedName} />
      ) : (
        <PersonForm
          name={selectedName}
          index={persons.findIndex((p) => p.name === selectedName)}
          onSubmit={() =>
            isValid &&
            mutation.mutate({
              data: { name: selectedName, new_password: password },
            })
          }
          onBack={needsPassword.length > 1 ? back : undefined}
        >
          <NewPasswordFields
            label="Password"
            password={password}
            confirm={confirmPassword}
            onPassword={setPassword}
            onConfirm={setConfirmPassword}
            disabled={mutation.isPending}
          />
          <FormError error={mutation.error} fallback="Failed to set password" />
          <Button
            type="submit"
            disabled={!isValid || mutation.isPending}
            loading={mutation.isPending}
            loadingText="Setting password..."
            fullWidth
          >
            Set Password
          </Button>
        </PersonForm>
      )}
    </AuthShell>
  );
}
