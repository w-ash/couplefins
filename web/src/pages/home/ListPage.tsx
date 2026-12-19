import { useId } from "react";
import type { ListKind } from "@/api/generated/model";
import { MainScroll } from "@/components/home/phone/MainScroll";
import { PhoneSearch } from "@/components/home/phone/PhoneSearch";
import {
  LIST_PAGES,
  OpenRecord,
  useOpenPage,
} from "@/components/home/record/record";
import { SegmentedControl } from "@/components/SegmentedControl";
import { useHomeList } from "@/hooks/useHomeList";
import { useIsMobile } from "@/hooks/useIsMobile";
import { useEditSearchParams } from "@/hooks/useSearchParam";
import { W } from "@/lib/home-words";
import { HOME, HOME_ROOT } from "@/lib/navigation";
import { HomeHeader } from "./HomeHeader";
import { type AddType, HomeList } from "./HomeList";

/** What each list's Add makes. */
export const LIST_ADDS: Partial<Record<ListKind, AddType>> = {
  projects: "project",
  tasks: "task",
  decisions: "decision",
  parties: "party",
  places: "place",
};

/** The menu entry of the Home page at `to`: its title and icon. */
export function pageRoute(to: string) {
  const route = HOME.routes.find((r) => r.to === to);
  if (!route) throw new Error(`No menu entry for ${to}`);
  return route;
}

/**
 * A Home list page: its title and the read's views as tabs, then the list. A view
 * change goes back to that view's own sort and grouping. On the phone the head holds
 * the search, and the views are a strip under it.
 */
export function ListPage({ kind }: { kind: ListKind }) {
  const { label, icon: Icon } = pageRoute(`${HOME_ROOT}/${LIST_PAGES[kind]}`);
  const headingId = useId();
  const phone = useIsMobile();
  const [, edit] = useEditSearchParams();
  const list = useHomeList(kind);
  const read = list.read;
  const views = read && read.controls.views.length > 0 && (
    <SegmentedControl
      label={W["shell.views_name"]}
      variant={phone ? "underline" : "fill"}
      value={read.view}
      onChange={(view) =>
        edit(
          (params) => {
            if (view === read.controls.views[0].key) {
              params.delete("view");
            } else params.set("view", view);
            params.delete("sort");
            params.delete("group");
          },
          { replace: true },
        )
      }
      options={read.controls.views.map((v) => ({
        value: v.key,
        label: v.label,
        count: v.count ?? undefined,
      }))}
    />
  );
  return (
    <OpenRecord value={useOpenPage(label)}>
      <MainScroll ready={!!read} />
      <HomeHeader
        titleId={headingId}
        title={label}
        right={phone ? <PhoneSearch page={label.toLowerCase()} /> : views}
      />
      {phone && views && <div className="px-4 pb-2">{views}</div>}
      <HomeList
        list={list}
        kind={kind}
        page={label.toLowerCase()}
        labelledBy={headingId}
        emptyIcon={<Icon aria-hidden />}
        adds={LIST_ADDS[kind]}
      />
    </OpenRecord>
  );
}
