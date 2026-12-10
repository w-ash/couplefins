"""The cutover checks: counts by type and status, every link, loops, open tasks and
decisions not under a project or with no owner (Proposed aside), and every former ID."""

from collections.abc import Mapping
from uuid import UUID

from attrs import define

from src.domain.entities.work import WorkItem, format_ref
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.work_graph import GraphItem, GraphLink, find_loop

_OPEN = frozenset({"open", "on_hold", "decided"})


@define(frozen=True, slots=True)
class TrackerChecks:
    counts: Mapping[str, Mapping[str, int]]
    links: tuple[tuple[str, str], ...]
    loops: tuple[tuple[str, ...], ...]
    unplaced: tuple[str, ...]
    unowned: tuple[str, ...]
    former_ids: Mapping[str, str]

    @property
    def passed(self) -> bool:
        return not (self.loops or self.unplaced or self.unowned)


def _chain(item: WorkItem, by_id: Mapping[UUID, WorkItem]) -> list[WorkItem]:
    chain: list[WorkItem] = []
    node: WorkItem | None = item
    while node is not None and node not in chain:
        chain.append(node)
        node = by_id.get(node.parent_id) if node.parent_id else None
    return chain


async def run_checks(uow: UnitOfWorkProtocol) -> TrackerChecks:
    async with uow:
        items = await uow.work_items.list_all()
        links = await uow.work_links.list_active()
        formers = await uow.former_ids.list_all()
    by_id = {i.id: i for i in items}
    ref = {i.id: format_ref(i.ref) for i in items}
    counts: dict[str, dict[str, int]] = {}
    for i in items:
        by_status = counts.setdefault(i.type, {})
        by_status[i.status] = by_status.get(i.status, 0) + 1
    loop = find_loop(
        [GraphItem(i.id, i.parent_id) for i in items],
        [GraphLink(x.item_id, x.blocker_id) for x in links],
    )
    live = [i for i in items if i.type in {"task", "decision"} and i.status in _OPEN]
    chains = {i.id: _chain(i, by_id) for i in live}
    return TrackerChecks(
        counts=counts,
        links=tuple(sorted((ref[x.item_id], ref[x.blocker_id]) for x in links)),
        loops=(tuple(ref[i] for i in loop),) if loop else (),
        unplaced=tuple(ref[i.id] for i in live if chains[i.id][-1].type != "project"),
        unowned=tuple(
            ref[i.id] for i in live if not any(n.owner_person_id for n in chains[i.id])
        ),
        former_ids={f: ref[item_id] for item_id, fs in formers.items() for f in fs},
    )


@define(frozen=True, slots=True)
class Manifest:
    """What the importer says it sent: counts by type then status, links, former IDs."""

    counts: Mapping[str, Mapping[str, int]]
    links: int
    former_ids: int


def compare_with_manifest(checks: TrackerChecks, manifest: Manifest) -> list[str]:
    """Every way the tracker differs from the manifest, in plain words; empty when none."""
    problems: list[str] = []
    for kind in sorted(set(checks.counts) | set(manifest.counts)):
        have, want = checks.counts.get(kind, {}), manifest.counts.get(kind, {})
        problems.extend(
            f"{kind} {status}: {have.get(status, 0)} in the tracker, "
            f"{want.get(status, 0)} in the manifest"
            for status in sorted(set(have) | set(want))
            if have.get(status, 0) != want.get(status, 0)
        )
    if len(checks.links) != manifest.links:
        problems.append(
            f"links: {len(checks.links)} in the tracker, {manifest.links} in the manifest"
        )
    if len(checks.former_ids) != manifest.former_ids:
        problems.append(
            f"former IDs: {len(checks.former_ids)} in the tracker, "
            f"{manifest.former_ids} in the manifest"
        )
    problems.extend(f"loop: {' -> '.join(loop)}" for loop in checks.loops)
    problems.extend(f"not under a project: {ref}" for ref in checks.unplaced)
    problems.extend(f"no owner: {ref}" for ref in checks.unowned)
    return problems
