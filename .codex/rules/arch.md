# Topology & Env
**DAG**: `contracts`<-`runtime`<-`infra`<-`api`. Ambiguity -> `runtime`. CI blocks violations.
**Env**: `uv` only. py3.12+ (PEP 695). `.env` driven via `settings.py`. Fail-fast on startup if DB URLs/provider keys miss (503/abort).
**Boundaries**: `Err` envelope maps all faults. Exceptions NEVER traverse layers. DB fault -> 500 fail-closed.
**Admin/CLI**: Fat `runtime/usecases`, thin `api/routes` & pure HTTP `runtime/cli.py`. JSONL stdout, operator errors stderr.
**Testing**: Async function-scoped `make_engine`. Clean CI skips if DB missing. Opt-in `RUN_DBOS_KILL_HARNESS=1`. Worker `READY` fires *after* bind (no `|| true` masking in Make).