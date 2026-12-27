---
paths:
  - "src/application/**"
---
# Application Layer Rules
- `runner.py` is the composition root — it wires infrastructure to domain (top-level infra imports are correct here)
- A use case is `async def verb_noun(uow: UnitOfWorkProtocol, ...) -> T` — no class, no `async with uow`, NEVER import infrastructure
- All use cases run through `execute_use_case(fn, *args)`, which rolls back on an error; a write commits as its last write, a read never commits
- Every Home write takes its `WriteContext` second (or in its Command) and goes through `use_cases/_shared/home_writes.py`; the status moves a plain write may make, the same for people and agents, are `STATUS_MOVES` in `src/domain/home_tiers.py`
- Name each new public use case in `chat/registry.py`: in a tool's `use_cases`, or in `NOT_IN_CHAT` with the reason
