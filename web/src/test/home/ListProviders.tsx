import { type QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";
import { MemoryRouter } from "react-router";
import { AddDialog } from "@/components/home/AddDialog";
import { RecordWriteProvider } from "@/components/home/record/useRecordWrite";
import { UndoToastProvider } from "@/components/UndoToast";
import { AnnounceProvider } from "@/hooks/useAnnounce";
import { createTestQueryClient } from "@/test/test-utils";

/**
 * What the shell gives a Home list: its queries, its address, the toast, the live region
 * and the dialog of its Adds.
 */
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
            <AnnounceProvider>
              <AddDialog>{children}</AddDialog>
            </AnnounceProvider>
          </RecordWriteProvider>
        </UndoToastProvider>
      </MemoryRouter>
    </QueryClientProvider>
  );
}
