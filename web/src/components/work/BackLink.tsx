import { ArrowLeft } from "lucide-react";
import { Link } from "react-router";

/** The link above a Work page's title, back to the page it opens from. */
export function BackLink({
  to = "/work",
  label = "Work",
}: {
  to?: string;
  label?: string;
}) {
  return (
    <Link
      to={to}
      className="mb-3 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
    >
      <ArrowLeft className="size-4" />
      {label}
    </Link>
  );
}
