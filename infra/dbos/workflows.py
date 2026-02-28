"""DBOS workflow registrations. Import this module BEFORE DBOS.launch().

C2A: placeholder only – no workflow body yet (that's C2C).
Import side-effect: decorators register functions with the DBOS registry.
"""

from __future__ import annotations

# Workflows are registered here as they are implemented in C2C+.
# This module must be imported in api/main.py lifespan before DBOS.launch().
#
# Example pattern (C2C):
#   from dbos import DBOS
#   @DBOS.workflow()
#   def run_workflow(run_id: str, user_text: str) -> str: ...
