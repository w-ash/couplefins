import { Search } from "lucide-react";
import { useState } from "react";
import { SearchBox } from "@/components/home/table/TableToolbar";
import { IconButton } from "@/components/IconButton";
import { useSearchParam } from "@/hooks/useSearchParam";
import { W } from "@/lib/home-words";

/**
 * The phone's search, at the end of a page's head: a Search button that opens the
 * search row under the head. The row shows while a search is set; its X clears it and
 * closes the row.
 */
export function PhoneSearch({ page }: { page: string }) {
  const [q] = useSearchParam("q");
  const [open, setOpen] = useState(false);
  return (
    <>
      <IconButton
        label={W["search.name"](page)}
        icon={Search}
        onClick={() => setOpen(true)}
        className="ml-auto"
      />
      {(open || !!q) && (
        <div className="flex basis-full">
          <SearchBox
            page={page}
            touch
            focused={open}
            onClose={() => setOpen(false)}
          />
        </div>
      )}
    </>
  );
}
