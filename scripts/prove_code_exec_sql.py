"""CLI wrapper for seeding a deterministic CODE_EXEC SQL proof row."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


async def _main() -> None:
    from infra.proofs.code_exec_sql import seed_code_exec_sql_proof

    run_id, count = await seed_code_exec_sql_proof()
    print(f"{run_id}|{count}")


if __name__ == "__main__":
    asyncio.run(_main())
