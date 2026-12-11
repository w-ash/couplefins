/** Advisory warnings from the server, one per line. */
export function WarningList({ warnings }: { warnings: string[] }) {
  return (
    <ul className="space-y-0.5">
      {warnings.map((w) => (
        <li key={w} className="text-xs text-warning-muted-foreground">
          {w}
        </li>
      ))}
    </ul>
  );
}
