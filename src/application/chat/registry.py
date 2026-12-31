"""Single source of truth for the chat assistant's capability surface.

Every chat tool is declared here once, as a ToolSpec binding its JSON schema
to its handler and the use cases it exposes. The API tool list and the tool
dispatch derive from REGISTRY; a write's confirmation runs the commit its
proposal stored.

The parity contract: anything a human can do through the app, the chatbot can
do for them — and nothing more. Every use case in src/application/use_cases
is reachable from a ToolSpec or named in NOT_IN_CHAT with the reason
(tests/unit/application/chat/test_registry_parity.py).
"""

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Literal, cast

from src.application.chat import home_tools, tool_executor, tools
from src.application.chat.pending_actions import PendingAction
from src.application.chat.protocols import ToolContext
from src.application.chat.subagent import run_subagent
from src.application.chat.user_data import strip_user_data
from src.config.settings import get_settings
from src.domain.exceptions import DomainError, ToolExecutionError

type ToolKind = Literal["read", "write", "agentic"]
type ToolHandler = Callable[
    [dict[str, object], ToolContext], Awaitable[dict[str, object]]
]


@dataclass(frozen=True, slots=True)
class ToolSpec:
    """One chat capability: schema, handler, and parity accounting.

    A read tool answers a query. A write tool proposes a change that commits
    only on confirmation, then broadcasts ``broadcast`` to open pages. An
    agentic tool is a capability (code execution, delegation, tool search);
    a server-executed one has no handler.
    """

    schema: Mapping[str, object]
    handler: ToolHandler | None
    use_cases: tuple[str, ...] = ()
    broadcast: str | None = None
    agentic: bool = False
    # Home tools serve chat and the remote endpoint for agents, never the
    # stdio MCP server.
    home_tool: bool = False
    # Deferred tools stay out of the prompt until tool search surfaces them.
    # Deferred is the default so new tools stay cheap; only the hot tools
    # (observed traffic) and agentic capabilities load up front.
    defer_loading: bool = True

    def __post_init__(self) -> None:
        if self.handler is None and not self.agentic:
            raise ValueError(
                f"{self.name}: only agentic server tools may omit a handler"
            )
        if self.agentic and self.defer_loading:
            raise ValueError(
                f"{self.name}: agentic capabilities must not be deferred — "
                "the model under-reaches for them as it is"
            )

    @property
    def name(self) -> str:
        return str(self.schema["name"])

    @property
    def kind(self) -> ToolKind:
        if self.agentic:
            return "agentic"
        return "read" if self.broadcast is None else "write"


# Lives here (not tool_executor.py) because it needs the registry's read
# toolset and executor: tool_executor is imported BY this module, so putting
# it there would create a cycle. Name resolution of REGISTRY/execute_tool
# happens at call time, after this module is fully loaded.
async def _handle_delegate_analysis(
    tool_input: dict[str, object], ctx: ToolContext
) -> dict[str, object]:
    question = str(tool_input.get("question", "")).strip()
    if not question:
        raise ToolExecutionError("question is required")
    scope = tool_input.get("scope")
    return await run_subagent(
        question,
        str(scope) if scope is not None else None,
        ctx,
        tools=build_subagent_tools(),
        execute_fn=execute_tool,
        cfg=get_settings().chat,
    )


REGISTRY: tuple[ToolSpec, ...] = (
    ToolSpec(
        home_tools.SEARCH_ITEMS_SCHEMA,
        home_tools.handle_search_items,
        ("read_home",),
        home_tool=True,
    ),
    ToolSpec(
        home_tools.GET_ITEM_SCHEMA,
        home_tools.handle_get_item,
        ("find_item", "read_home", "record_history"),
        home_tool=True,
    ),
    ToolSpec(
        home_tools.UPDATE_ITEM_SCHEMA,
        home_tools.handle_update_item,
        ("update_item",),
        broadcast="home",
        home_tool=True,
    ),
    ToolSpec(
        home_tools.ADD_ITEM_SCHEMA,
        home_tools.handle_add_item,
        ("create_item",),
        broadcast="home",
        home_tool=True,
    ),
    ToolSpec(
        tools.GET_SETTLEMENT_BALANCE_SCHEMA,
        tool_executor.handle_settlement_balance,
        ("get_settle_up_data",),
        defer_loading=False,
    ),
    ToolSpec(
        tools.GET_BUDGET_OVERVIEW_SCHEMA,
        tool_executor.handle_budget_overview,
        ("get_budget_overview",),
        defer_loading=False,
    ),
    ToolSpec(
        tools.SEARCH_TRANSACTIONS_SCHEMA,
        tool_executor.handle_search_transactions,
        ("search_transactions",),
        defer_loading=False,
    ),
    ToolSpec(
        tools.GET_SPENDING_BY_GROUP_SCHEMA,
        tool_executor.handle_spending_by_group,
        ("get_budget_overview",),
    ),
    ToolSpec(
        tools.GET_SPENDING_TRENDS_SCHEMA,
        tool_executor.handle_spending_trends,
        ("get_spending_trends",),
    ),
    ToolSpec(
        tools.GET_DASHBOARD_STATUS_SCHEMA,
        tool_executor.handle_dashboard_status,
        ("get_settle_up_data",),
    ),
    ToolSpec(tools.GET_TAGS_SCHEMA, tool_executor.handle_get_tags, ("get_tags",)),
    ToolSpec(
        tools.GET_HOUSE_SUMMARY_SCHEMA,
        tool_executor.handle_get_house_summary,
        # The House figures carry the home's settings, loans, and
        # obligations, so the tool also covers what the Ownership page's
        # House setup and its loan and obligation lists read.
        (
            "get_house",
            "get_co_owned_asset",
            "list_loans",
            "list_obligations",
        ),
    ),
    ToolSpec(
        tools.GET_ACCOUNTS_SCHEMA,
        tool_executor.handle_get_accounts,
        ("list_accounts",),
    ),
    ToolSpec(
        tools.GET_TRANSACTION_HISTORY_SCHEMA,
        tool_executor.handle_get_transaction_history,
        ("get_transaction_edits",),
    ),
    ToolSpec(
        tools.GET_BUDGETS_SCHEMA,
        tool_executor.handle_get_budgets,
        ("list_budgets",),
    ),
    ToolSpec(
        tools.GET_CATEGORY_SETUP_SCHEMA,
        tool_executor.handle_get_category_setup,
        ("list_unmapped_categories",),
    ),
    ToolSpec(
        tools.GET_UPLOAD_HISTORY_SCHEMA,
        tool_executor.handle_get_upload_history,
        ("get_upload_history",),
    ),
    ToolSpec(
        tools.GET_RECONCILIATION_REPORT_SCHEMA,
        tool_executor.handle_get_reconciliation_report,
        ("get_reconciliation",),
    ),
    ToolSpec(
        tools.GET_SETTLEMENT_ACTIVITY_SCHEMA,
        tool_executor.handle_get_settlement_activity,
        (
            "find_settlement_candidates",
            "list_settlement_merchants",
        ),
    ),
    ToolSpec(
        tools.GET_DASHBOARD_SUMMARY_SCHEMA,
        tool_executor.handle_get_dashboard_summary,
        ("get_dashboard",),
    ),
    ToolSpec(
        tools.GET_ADJUSTMENTS_PREVIEW_SCHEMA,
        tool_executor.handle_get_adjustments_preview,
        ("preview_adjustments",),
    ),
    ToolSpec(
        tools.UPDATE_BUDGET_SCHEMA,
        tool_executor.handle_update_budget,
        # update_budget (PUT /budgets/{id}) is covered by this tool's
        # upsert semantics via save_budget — capability parity, not
        # endpoint parity.
        ("save_budget", "update_budget"),
        broadcast="budgets",
    ),
    ToolSpec(
        tools.UPDATE_TRANSACTION_SPLIT_SCHEMA,
        tool_executor.handle_update_transaction_split,
        ("update_transaction_splits",),
        broadcast="transactions",
    ),
    ToolSpec(
        tools.BULK_UPDATE_TRANSACTIONS_SCHEMA,
        tool_executor.handle_bulk_update_transactions,
        # The confirm step composes the apply_ functions in one unit of work.
        (
            "bulk_update_transactions",
            "bulk_modify_tags",
            "apply_bulk_transaction_updates",
            "apply_bulk_tag_changes",
        ),
        broadcast="transactions",
    ),
    ToolSpec(
        tools.DELETE_BUDGET_SCHEMA,
        tool_executor.handle_delete_budget,
        ("delete_budget",),
        broadcast="budgets",
    ),
    ToolSpec(
        tools.COPY_BUDGETS_SCHEMA,
        tool_executor.handle_copy_budgets,
        ("copy_budgets",),
        broadcast="budgets",
    ),
    ToolSpec(
        tools.MANAGE_CATEGORY_GROUP_SCHEMA,
        tool_executor.handle_manage_category_group,
        (
            "create_category_group",
            "update_category_group",
            "delete_category_group",
        ),
        broadcast="reconciliation",
    ),
    ToolSpec(
        tools.MAP_CATEGORIES_SCHEMA,
        tool_executor.handle_map_categories,
        ("bulk_update_mappings",),
        broadcast="reconciliation",
    ),
    ToolSpec(
        tools.SET_CATEGORY_PERSONAL_SCHEMA,
        tool_executor.handle_set_category_personal,
        ("update_category",),
        broadcast="reconciliation",
    ),
    ToolSpec(
        tools.FINALIZE_PERIOD_SCHEMA,
        tool_executor.handle_finalize_period,
        ("finalize_period",),
        broadcast="reconciliation",
    ),
    ToolSpec(
        tools.UNFINALIZE_PERIOD_SCHEMA,
        tool_executor.handle_unfinalize_period,
        ("unfinalize_period",),
        broadcast="reconciliation",
    ),
    ToolSpec(
        tools.RECORD_SETTLEMENT_SCHEMA,
        tool_executor.handle_record_settlement,
        ("record_settlement",),
        broadcast="settlements",
    ),
    ToolSpec(
        tools.WAIVE_SETTLEMENT_SCHEMA,
        tool_executor.handle_waive_settlement,
        ("record_waived_settlement",),
        broadcast="settlements",
    ),
    ToolSpec(
        tools.DELETE_SETTLEMENT_SCHEMA,
        tool_executor.handle_delete_settlement,
        ("delete_settlement",),
        broadcast="settlements",
    ),
    ToolSpec(
        tools.LINK_SETTLEMENT_TRANSACTION_SCHEMA,
        tool_executor.handle_link_settlement_transaction,
        ("mark_transaction_as_settlement",),
        broadcast="settlements",
    ),
    ToolSpec(
        tools.UNLINK_SETTLEMENT_TRANSACTION_SCHEMA,
        tool_executor.handle_unlink_settlement_transaction,
        ("unlink_settlement_transaction",),
        broadcast="settlements",
    ),
    ToolSpec(
        tools.MANAGE_SETTLEMENT_MERCHANT_SCHEMA,
        tool_executor.handle_manage_settlement_merchant,
        (
            "create_settlement_merchant",
            "delete_settlement_merchant",
        ),
        broadcast="settlements",
    ),
    ToolSpec(tools.CODE_EXECUTION_SCHEMA, None, agentic=True, defer_loading=False),
    ToolSpec(
        tools.DELEGATE_ANALYSIS_SCHEMA,
        _handle_delegate_analysis,
        agentic=True,
        defer_loading=False,
    ),
    ToolSpec(tools.TOOL_SEARCH_SCHEMA, None, agentic=True, defer_loading=False),
)

_SPECS_BY_NAME: dict[str, ToolSpec] = {spec.name: spec for spec in REGISTRY}

# Read tools are callable both directly and from the sandbox. Listing both
# callers deviates from the docs' pick-one guidance on purpose: direct calls
# answer one-shot questions without container spin-up, programmatic calls
# let sandbox code aggregate large results. Write and agentic tools NEVER
# get allowed_callers — mutations stay two-phase behind human confirmation,
# and delegation stays a top-level decision.
_READ_ALLOWED_CALLERS: tuple[str, ...] = ("direct", "code_execution_20260120")


def _stamp_cache(tools_out: list[dict[str, object]], idx: int) -> None:
    """Stamp the ephemeral cache breakpoint on ``tools_out[idx]``.

    A no-op for ``idx < 0`` (empty tier), so callers can pass
    ``len(tier) - 1`` unconditionally.
    """
    if idx >= 0:
        tools_out[idx]["cache_control"] = {"type": "ephemeral"}


# --- Page-contextual tool routing ------------------------------------------
#
# Rule-based context routing: the web client sends the coarse UI section the
# user is on, and the deferred read tools relevant to that section are
# promoted into the loaded set. Rule-based (not semantic) is the right call
# at this scale — below ~50 tools a validated rule map is deterministic,
# free, and more accurate than a retriever, and a UI route is the cleanest
# domain signal there is. Each page's promotions ride a dedicated cache
# breakpoint (the promoted segment in ``build_tools``), so the invariant
# core stays cached across navigation while a section's tools cache across
# that section's turns.
#
# The single page registry — the backend is the source of truth; the web
# client's SECTION_BY_SEGMENT map (web/src/components/chat/ChatPanel.tsx)
# mirrors these keys and is kept in sync by hand. Unknown/absent pages
# promote nothing. The mobile full-screen chat page (/ask) is deliberately
# unmapped — there is no domain signal on the chat page itself — and so are
# Settings and the Home pages.
# A canonical page with no promotions would be an empty tuple value here.
_PAGE_TOOL_HINTS: Mapping[str, tuple[str, ...]] = {
    "dashboard": ("get_dashboard_summary", "get_dashboard_status"),
    "transactions": ("get_transaction_history", "get_tags"),
    "settle": ("get_settlement_activity", "get_adjustments_preview"),
    "budget": ("get_budgets", "get_spending_by_group", "get_category_setup"),
    "insights": ("get_spending_trends", "get_spending_by_group"),
    "upload": ("get_upload_history", "get_reconciliation_report", "get_accounts"),
    "ownership": ("get_house_summary",),
}

# Derived, never hand-maintained — the hints map is the one page registry.
_CANONICAL_PAGES: frozenset[str] = frozenset(_PAGE_TOOL_HINTS)

# The per-page promotion ceiling, DERIVED not hand-set: the loaded set must
# stay under the ~10-tool accuracy ceiling, and everything not deferred (the
# invariant prefix plus the agentic server blocks) is always loaded, so a
# page may promote at most ``10 - <always-loaded>`` deferred reads.
_TOOL_CEILING = 10
_MAX_PROMOTED_PER_PAGE = _TOOL_CEILING - sum(1 for s in REGISTRY if not s.defer_loading)


def _require_read(name: str, where: str) -> ToolSpec:
    """The read tool ``name``. Raise ValueError naming ``where`` otherwise."""
    spec = _SPECS_BY_NAME.get(name)
    if spec is None:
        raise ValueError(f"{where}: unknown tool {name!r}")
    if spec.kind != "read":
        raise ValueError(f"{where}: {name!r} is {spec.kind!r}, not a read")
    return spec


def _validate_page_hints(hints: Mapping[str, tuple[str, ...]]) -> None:
    """Fail at import if the hint map drifts from the registry.

    Same posture as ``ToolSpec.__post_init__``: an invalid routing table
    cannot exist past import. Guards the ways the hand-maintained map
    rots — a tool name that no longer exists (or stopped being a deferred
    read) and silent breach of the derived per-page ceiling. The
    unknown-page branch is vacuous for the module map (``_CANONICAL_PAGES``
    is derived from it) but still guards arbitrary maps passed by tests.
    """
    for page, names in hints.items():
        if page not in _CANONICAL_PAGES:
            raise ValueError(
                f"_PAGE_TOOL_HINTS: {page!r} is not a canonical page "
                f"({sorted(_CANONICAL_PAGES)})"
            )
        if len(names) > _MAX_PROMOTED_PER_PAGE:
            raise ValueError(
                f"_PAGE_TOOL_HINTS[{page!r}]: promotes {len(names)} tools, "
                f"exceeds the derived ceiling of {_MAX_PROMOTED_PER_PAGE}"
            )
        for name in names:
            if not _require_read(name, f"_PAGE_TOOL_HINTS[{page!r}]").defer_loading:
                raise ValueError(
                    f"_PAGE_TOOL_HINTS[{page!r}]: {name!r} is already loaded "
                    "(not deferred) — promoting it is a no-op that wastes budget"
                )


_validate_page_hints(_PAGE_TOOL_HINTS)


def canonical_page(page: str | None) -> str | None:
    """The validated page key, or None for anything unrecognized.

    The prompt layer must never reflect arbitrary client strings — gate the
    request's page through this before it reaches any model-facing text.
    """
    return page if page in _CANONICAL_PAGES else None


def _promoted_tool_names(page: str | None) -> frozenset[str]:
    """Deferred read tools to load eagerly for the user's current UI section.

    Unknown or absent pages promote nothing — the surface degrades cleanly
    to the static core plus tool-search discovery.
    """
    return frozenset(_PAGE_TOOL_HINTS.get(page or "", ()))


def build_tools(
    *, enable_code_execution: bool = True, page: str | None = None
) -> list[dict[str, object]]:
    """Anthropic tool list in three cache tiers: prefix, promoted, rest.

    - **prefix** — the always-hot curated core (the hot reads plus
      delegate_analysis). Page-INVARIANT and byte-stable; its last entry
      carries the primary tools breakpoint, so navigating between UI
      sections never invalidates it.
    - **promoted** — the deferred reads ``page`` surfaces for the current
      section (see ``_PAGE_TOOL_HINTS``). Carries its own breakpoint, so a
      section's tools cache across that section's turns and only this
      segment is rewritten on navigation. Empty (no breakpoint) when the
      page promotes nothing.
    - **rest** — the raw ``{type, name}`` server-tool blocks (which reject a
      cache stamp) and the deferred pool surfaced on demand via tool search.
      Uncached.

    Order within each tier follows registry order (deterministic —
    reordering invalidates the cache). Shallow copies keep stamps off the
    schema constants.

    CACHE-BREAKPOINT BUDGET (API cap: 4, fully spent — never add a fifth):
    tools prefix (1) + promoted segment (1, promoting pages only) + system
    primer (1, system_prompt.py) + the automatic message breakpoint (1,
    top-level cache_control in anthropic_adapter.py — it spends a slot like
    any explicit stamp, and the API rejects the request once five are set).
    """
    promoted_names = _promoted_tool_names(page)
    prefix: list[dict[str, object]] = []  # always-hot, cached, page-invariant
    promoted: list[dict[str, object]] = []  # page-promoted reads, cached per page
    rest: list[dict[str, object]] = []  # server blocks + deferred pool, uncached
    for spec in REGISTRY:
        if spec.name == "code_execution" and not enable_code_execution:
            continue
        tool = dict(spec.schema)
        if spec.handler is None:  # raw server-tool block (agentic, API-owned)
            rest.append(tool)
            continue
        if enable_code_execution and spec.kind == "read":
            tool["allowed_callers"] = list(_READ_ALLOWED_CALLERS)
        if not spec.defer_loading:
            prefix.append(tool)  # curated core + dispatched agentic
        elif spec.name in promoted_names:
            promoted.append(tool)  # loaded + cached for this section
        else:
            tool["defer_loading"] = True
            rest.append(tool)  # deferred: discovered via tool search
    _stamp_cache(prefix, len(prefix) - 1)
    _stamp_cache(promoted, len(promoted) - 1)  # no-op when nothing promoted
    return prefix + promoted + rest


# The research subagent's hot set: the reads an investigation reaches for
# most. Same progressive-disclosure discipline as the main loop — kept under
# the ~10 ceiling with the long tail deferred behind tool search. It matters
# more here than anywhere: the subagent runs at low effort, where a bloated
# tool list most degrades selection.
_SUBAGENT_HOT_TOOLS: frozenset[str] = frozenset({
    "search_transactions",
    "get_settlement_balance",
    "get_budget_overview",
    "get_spending_trends",
    "get_spending_by_group",
    "get_transaction_history",
    "get_settlement_activity",
})


def _validate_subagent_hot(names: frozenset[str]) -> None:
    """Fail at import if the hot set drifts from the registry.

    Same posture as ``_validate_page_hints``: this map is hand-maintained
    and rots the same ways — a renamed tool or a non-read would otherwise
    just silently shrink the subagent's loaded set.
    """
    for name in names:
        _require_read(name, "_SUBAGENT_HOT_TOOLS")


_validate_subagent_hot(_SUBAGENT_HOT_TOOLS)


def build_subagent_tools() -> list[dict[str, object]]:
    """Read-only toolset for the research subagent.

    The ``read`` slice only — no mutations, no code execution, no nested
    delegate_analysis (delegation is one level deep), and no
    ``allowed_callers`` (the subagent has no sandbox to call from). A
    curated hot set loads upfront; the remaining reads defer behind the
    trailing tool-search block so the subagent can still reach them. The
    cache breakpoint sits on the last hot tool — never the raw search block,
    which rejects cache_control.
    """
    tool_list: list[dict[str, object]] = []
    last_hot = -1
    for spec in REGISTRY:
        if spec.kind != "read":
            continue
        tool = dict(spec.schema)
        if spec.name in _SUBAGENT_HOT_TOOLS:
            last_hot = len(tool_list)
        else:
            tool["defer_loading"] = True
        tool_list.append(tool)
    tool_list.append(dict(_SPECS_BY_NAME["tool_search_tool_bm25"].schema))
    _stamp_cache(tool_list, last_hot)
    return tool_list


async def execute_tool(
    name: str,
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    """Dispatch a tool call to its handler and return a summary dict."""
    spec = _SPECS_BY_NAME.get(name)
    if spec is None:
        raise ToolExecutionError(f"Unknown tool: {name}")
    if spec.handler is None:
        raise ToolExecutionError(f"Tool '{name}' executes server-side")
    # Input sanitizer: the model may echo user_data-wrapped values back
    # as tool inputs — strip the tags here (the single dispatch point) so
    # they can never break lookups or persist into stored tool_input.
    tool_input = cast(dict[str, object], strip_user_data(tool_input))
    try:
        return await spec.handler(tool_input, ctx)
    except DomainError:
        raise
    except Exception as e:
        raise ToolExecutionError(f"Tool '{name}' failed: {e}") from e


async def execute_confirmed_action(
    action: PendingAction,
) -> tuple[dict[str, object], str | None]:
    """Run a confirmed action. Return its result and the entity to broadcast."""
    return await action.run(), _SPECS_BY_NAME[action.tool_name].broadcast


# --- Parity accounting (asserted by test_registry_parity.py) ---

# Every use case that no chat tool reaches, with the reason. A new use case is
# named in a tool's use_cases or here, or the parity test fails.
NOT_IN_CHAT: Final[Mapping[str, str]] = MappingProxyType({
    **dict.fromkeys(
        (
            "login",
            "apple_login",
            "link_apple_id",
            "end_sessions",
            "confirm_password",
            "holds_session_number",
            "set_password",
            "change_password",
            "reset_partner_password",
            "setup_couple",
            "update_person",
        ),
        "Human-only: sign-in, the couple's setup, and a person's preferences.",
    ),
    **dict.fromkeys(
        (
            "save_co_owned_asset",
            "record_manual_transaction",
            "delete_manual_transaction",
        ),
        "Entered on the Ownership page; get_house_summary reads them.",
    ),
    "list_manual_transactions": (
        "The list behind the Ownership page's delete buttons. Chat reads the credits"
        " through get_house_summary and finds a row with search_transactions."
    ),
    **dict.fromkeys(
        (
            "create_loan",
            "replace_loan",
            "close_loan",
            "update_loan_statement",
            "delete_loan",
            "create_obligation",
            "update_obligation",
            "delete_obligation",
            "mark_obligation_paid",
            "add_loan_payment_obligations",
            "find_obligation_payment_candidates",
        ),
        "Loans and obligations are entered and linked to their payments on the Ownership"
        " page, where only a person confirms; get_house_summary reads them.",
    ),
    **dict.fromkeys(
        ("mark_account_joint", "unmark_account_joint"),
        "Structural: a joint account re-keys both partners' rows, an Upload page decision.",
    ),
    **dict.fromkeys(
        (
            "create_token",
            "rotate_token",
            "revoke_token",
            "end_overlap",
            "list_tokens",
            "find_current_by_name",
        ),
        "Service tokens are credentials, managed on the Settings page and the CLI;"
        " a chat never mints or sees one.",
    ),
    **dict.fromkeys(
        (
            "add_blocker",
            "end_blocker",
            "end_item_blocker",
            "set_date",
            "add_item_place",
            "end_item_place",
            "create_party",
            "update_party",
            "merge_parties",
            "create_place",
            "update_place",
            "move_item",
            "reorder_item",
            "apply_move",
            "plan_move",
            "plan_merge",
            "unmerge",
            "create_phase",
            "update_phase",
            "merge_items",
            "choose_options",
            "confirm_decision",
            "reopen_decision",
        ),
        "The home records' structural writes are made on the Home pages, beside the rules"
        " and the history. Chat changes an item's fields or adds one.",
    ),
    **dict.fromkeys(
        (
            "undo_change",
            "agent_changes_for",
            "agent_write",
            "log_words",
            "open_captures",
            "file_capture",
            "dismiss_capture",
        ),
        "A person undoes an agent's change, and files or dismisses a capture, on"
        " the Home page, where both values show side by side; agents"
        " read and file captures on the MCP endpoint.",
    ),
    **dict.fromkeys(
        (
            "first_view",
            "history_in_words",
            "home_list",
            "home_record",
            "home_counts",
            "home_summary",
            "home_pickers",
            "needs_you",
            "review_list",
            "whole_runs",
            "area_view",
            "area_trends",
            "cost_lines_for",
        ),
        "Views of the Home pages; chat answers the same questions with search_items.",
    ),
    **dict.fromkeys(
        ("preview_csv", "upload_csv", "export_adjustments"),
        "Chat has no file input or output.",
    ),
    **dict.fromkeys(
        (
            "seed_category_groups",
            "seed_settlement_merchants",
            "list_persons",
            "list_category_groups",
        ),
        "Plumbing chat consumes outside the tool loop, or startup seeding.",
    ),
    **dict.fromkeys(
        (
            "authenticate_token",
            "export_home",
            "newest_change_id",
            "push_snapshots",
            "compose_notices",
            "tick",
            "capture",
            "read_meta",
            "read_transactions",
            "read_ledger_year",
        ),
        "Reached by service tokens on /api/ext only.",
    ),
    **dict.fromkeys(
        (
            "agent_update_item",
            "agent_create_item",
            "agent_set_date",
            "agent_set_party",
            "agent_merge_party",
            "agent_set_place",
            "agent_place_item",
            "agent_set_phase",
            "agent_move_item",
            "agent_order_item",
            "agent_apply_batch",
            "agent_undo_batch",
            "agent_merge_item",
            "agent_delete_item",
            "agent_choose",
            "agent_reopen",
        ),
        "Agents' writes, on the remote MCP endpoint only.",
    ),
    **dict.fromkeys(
        (
            "moved_since",
            "undo_write",
            "merge_of",
            "call_changes",
            "undo_merge",
            "standing_values",
            "undo_batch",
        ),
        "Undo of an agent's non-item change, reached through undo_change on the Home"
        " page, and of a whole batch, through agent_undo_batch on the remote MCP"
        " endpoint; chat changes an item's fields with update_item.",
    ),
    "item_link": "An item's page, for the links in agents' replies on the remote MCP"
    " endpoint; chat gives each item's url in search_items and get_item.",
    "list_phases": "The phases in order, for agents on the remote MCP endpoint;"
    " chat reads each project's phase on search_items and get_item.",
    "undo_counts": "The CLI's count of undone agent changes per token.",
})
