import { LogOut } from "lucide-react";
import { Link } from "react-router";
import { useLogout } from "@/api/generated/auth/auth";
import { useGetPersons } from "@/api/generated/persons/persons";
import { IconButton } from "@/components/IconButton";
import { PersonAvatar } from "@/components/PersonAvatar";
import { useLoggedOut } from "@/hooks/useLoggedOut";
import { cn } from "@/lib/cn";
import { useIdentityStore } from "@/lib/identity";
import { SETTINGS_ROUTE } from "@/lib/navigation";
import { usePersonMaps } from "@/lib/persons";

/**
 * The signed-in person, a link to Settings: with their name and Log out (`touch` in the
 * phone's More, `compact` in the sidebar), or the avatar alone, named by the name, at
 * the foot of the rail.
 */
export function LoggedInUser({
  size = "touch",
}: {
  size?: "touch" | "compact" | "rail";
}) {
  const currentPersonId = useIdentityStore((s) => s.currentPersonId);
  const currentPersonName = useIdentityStore((s) => s.currentPersonName);
  const { data: persons } = useGetPersons();
  const { getPersonIndex } = usePersonMaps(persons);
  const loggedOut = useLoggedOut();
  const logoutMutation = useLogout({ mutation: { onSuccess: loggedOut } });

  if (!currentPersonName) return null;
  const avatar = (
    <PersonAvatar
      name={currentPersonName}
      index={getPersonIndex(currentPersonId ?? "")}
      size="sm"
    />
  );
  if (size === "rail") {
    return (
      <Link
        to={SETTINGS_ROUTE.to}
        aria-label={currentPersonName}
        className="flex size-10 items-center justify-center rounded-lg hover:bg-muted"
      >
        {avatar}
      </Link>
    );
  }
  const compact = size === "compact";

  return (
    <div className={cn("flex items-center gap-2", !compact && "px-3 py-1")}>
      <Link
        to={SETTINGS_ROUTE.to}
        className={cn(
          "flex min-w-0 flex-1 items-center gap-2 rounded-lg transition-colors hover:bg-muted",
          compact ? "-mx-1 px-1 py-1" : "min-h-11",
        )}
      >
        {avatar}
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
