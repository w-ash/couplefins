import { AlertTriangle } from "lucide-react";
import type { ReactNode } from "react";
import { CoupleFinsLogo } from "@/components/CoupleFinsLogo";
import { ThemeToggle } from "@/components/ThemeToggle";
import { cn } from "@/lib/cn";

/** A full screen before the app opens: the theme toggle, a mark, a title, then the content. */
export function AuthShell({
  warning = false,
  title,
  subtitle,
  children,
}: {
  /** A warning mark in place of the logo. */
  warning?: boolean;
  title: string;
  subtitle: string;
  children: ReactNode;
}) {
  return (
    <div className="min-h-screen bg-background">
      <header className="flex justify-end px-6 pt-4">
        <ThemeToggle />
      </header>
      <main className="mx-auto max-w-md px-6 py-12">
        <div className="mb-8 text-center">
          <div
            className={cn(
              "mb-4 inline-flex items-center justify-center rounded-full p-3",
              warning ? "bg-warning-muted" : "bg-primary-muted",
            )}
          >
            {warning ? (
              <AlertTriangle className="size-6 text-warning" />
            ) : (
              <CoupleFinsLogo className="size-6 text-primary" />
            )}
          </div>
          <h1 className="font-semibold text-2xl text-foreground">{title}</h1>
          <p className="mt-2 text-sm text-muted-foreground">{subtitle}</p>
        </div>
        {children}
      </main>
    </div>
  );
}
