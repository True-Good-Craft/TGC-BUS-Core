# Running Tests

## Full suite
```bash
pytest -q
```

## Layers (markers)
```bash
pytest -q -m unit
pytest -q -m api
pytest -q -m integration
pytest -q -m smoke
```

## Strictness checks
```bash
pytest -q --strict-markers
pytest -q -W error::DeprecationWarning
```

## Marker meaning
- `unit`: isolated logic and static contract tests, no app server startup required.
- `api`: route contract tests through `TestClient` + isolated test DB.
- `integration`: cross-component flows across services, SQLite persistence, or filesystem/journal boundaries.
- `smoke`: representative in-process end-to-end workflows across primary capability components (advisory; does not replace `scripts/smoke_isolated.ps1` or packaged launch smoke—see `docs/TESTING_POLICY.md`).
- `slow` / `bus_dev`: secondary execution modifiers kept separate from the primary category.

## Runtime target
Typical local runtime target is under ~30 seconds on a warm environment.
