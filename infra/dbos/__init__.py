"""DBOS infra package: config factory + workflow registration + launch helpers."""


def register_workflows() -> None:
    """Import all DBOS workflow modules to trigger @DBOS.workflow/@DBOS.step registration.

    Must be called AFTER DBOS() constructor and BEFORE DBOS.launch().
    Safe to call multiple times (module import is idempotent).
    Kill-safe: registry survives destroy(destroy_registry=False) default, so
    re-registration on restart is additive, not conflicting.
    """
    import infra.dbos.workflows as _  # noqa: F401
