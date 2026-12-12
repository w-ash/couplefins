---
paths:
  - "src/infrastructure/**"
---
# Infrastructure Layer Rules
- NEVER expose ORM models to application/domain — convert via `_to_domain()` / `_to_model()`
- An entity's repository subclasses `BaseRepository` (`NoDeleteRepository` for permanent history) from `repositories/base.py`, which gives `get_by_ids`, `save_batch`, and the query helpers; add batch-first methods for the rest
- `models/__init__.py` is the canonical import point — all models register with `Base.metadata` there
