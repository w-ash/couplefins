import { type QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";
import { MemoryRouter } from "react-router";
import { RecordWriteProvider } from "@/components/home/record/useRecordWrite";
import { UndoToastProvider } from "@/components/UndoToast";
import { AnnounceProvider } from "@/hooks/useAnnounce";
import { createTestQueryClient } from "@/test/test-utils";

/** What the shell gives a Home list: its queries, its address, the toast and the live region. */
export function ListProviders({
  url,
  client: given,
  children,
}: {
  url: string;
  client?: QueryClient;
  children: ReactNode;
}) {
  const [client] = useState(() => given ?? createTestQueryClient());
  return (
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[url]}>
        <UndoToastProvider>
          <RecordWriteProvider>
            <AnnounceProvider>{children}</AnnounceProvider>
          </RecordWriteProvider>
        </UndoToastProvider>
      </MemoryRouter>
    </QueryClientProvider>
  );
}
