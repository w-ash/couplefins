import { Navigate, Route, Routes, useLocation } from "react-router";
import type { ListKind } from "@/api/generated/model";
import { LIST_PAGES } from "@/components/home/record/record";
import { RecordWriteProvider } from "@/components/home/record/useRecordWrite";
import { AnnounceProvider } from "@/hooks/useAnnounce";
import { useIsMobile } from "@/hooks/useIsMobile";
import { AddressLocationProvider, backgroundOf } from "@/hooks/useSearchParam";
import { HOME_ROOT } from "@/lib/navigation";
import { ListPage } from "./ListPage";
import { NeedsYouPage } from "./NeedsYouPage";
import { RecordRoute } from "./RecordRoute";

/**
 * Every Home page, as one set of routes under `/home`. A record open in the panel keeps
 * the page under it: the routes render the address's `background`, and the page's body
 * shows the record the address names beside it. An address with no background shows the
 * record's own page, as every address does on the phone, which has no panel. Status
 * writes go one at a time per record, from a row and from the record alike.
 */
export function HomeShell() {
  const location = useLocation();
  const phone = useIsMobile();
  const background = phone ? null : backgroundOf(location);
  return (
    <AnnounceProvider>
      <AddressLocationProvider value={location}>
        <RecordWriteProvider>
          <div className="flex min-h-0 flex-1 flex-col">
            <Routes location={background ?? location}>
              <Route
                index
                element={<Navigate to={`${HOME_ROOT}/projects`} replace />}
              />
              {(Object.keys(LIST_PAGES) as ListKind[]).map((kind) => (
                <Route
                  key={kind}
                  path={LIST_PAGES[kind]}
                  element={<ListPage kind={kind} />}
                />
              ))}
              <Route path="needs-you" element={<NeedsYouPage />} />
              <Route path=":page/:id" element={<RecordRoute />} />
              <Route path="*" element={<Navigate to={HOME_ROOT} replace />} />
            </Routes>
          </div>
        </RecordWriteProvider>
      </AddressLocationProvider>
    </AnnounceProvider>
  );
}
