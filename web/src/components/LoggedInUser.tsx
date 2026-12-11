import { useQueryClient } from "@tanstack/react-query";
import { LogOut } from "lucide-react";
import { Link } from "react-router";
import { useLogout } from "@/api/generated/auth/auth";
import { useGetPersons } from "@/api/generated/persons/persons";
import { IconButton } from "@/components/IconButton";
import { PersonAvatar } from "@/components/PersonAvatar";
import { cn } from "@/lib/cn";
import { useIdentityStore } from "@/lib/identity";
import { usePersonMaps } from "@/lib/persons";

export function LoggedInUser({
  compact,
}: {
  /** Tighter spacing for sidebar (desktop). Omit for touch-friendly sizing (mobile). */
  compact?: boolean;
}) {
  const currentPersonId = useIdentityStore((s) => s.currentPersonId);
  const currentPersonName = useIdentityStore((s) => s.currentPersonName);
  const { data: persons } = useGetPersons();
  const { getPersonIndex } = usePersonMaps(persons);
  const queryClient = useQueryClient();

  const logoutMutation = useLogout({
    mutation: {
      onSuccess: () => {
        useIdentityStore.getState().clearIdentity();
        queryClient.clear();
      },
    },
  });

  if (!currentPersonName) return null;

  return (
    <div className={cn("flex items-center gap-2", !compact && "px-3 py-1")}>
      <Link
        to="/account"
        className={cn(
          "flex min-w-0 flex-1 items-center gap-2 rounded-lg transition-colors hover:bg-muted",
          compact ? "-mx-1 px-1 py-1" : "py-0.5",
        )}
      >
        <PersonAvatar
          name={currentPersonName}
          index={getPersonIndex(currentPersonId ?? "")}
          size="sm"
        />
        <span className="flex-1 truncate text-sm font-medium text-foreground">
          {currentPersonName}
        </span>
      </Link>
      <IconButton
        label="Log out"
        icon={LogOut}
        pending={logoutMutation.isPending}
        onClick={() => logoutMutation.mutate()}
      />
    </div>
  );
}
