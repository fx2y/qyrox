# ADR 002: SQLite-Driven HTN, Knowledge & Execution

## Status
Accepted

## Context
Markdown-based agent specs degrade. LLMs hallucinate deps, miss source-code boundaries, and repeat mistakes due to context truncation. A durable, queryable, schema-enforced knowledge graph is mandatory to drive deterministic, fail-closed agent execution across complex, mutating codebases.

## Decision
Adopt **SQLite** (`STRICT` tables) as the sole medium for declarative workflows, institutional memory, and executable QA. Split across four DBs:

### 1. `02-htn.sqlite` (Hierarchical Task Network)
The agent's deterministic planner. A strict DAG of work.
- **Schema**: `cycle` -> `task` (WBS: epic/task/subtask) -> `task_dep` (blocks/enables/verifies).
- **Grounding**: Tasks map strictly to `target_path` and `target_symbol`. No vague goals.
- **Snippets**: `snippet` tables inject raw, syntax-perfect templates (`lang`, `body`) via `task_snippet`, eliminating LLM creative drift.
- **Query**:
  ```sql
  SELECT t.wbs, t.target_path, s.body
  FROM task t
  JOIN task_snippet ts ON t.id = ts.task_id AND ts.role = 'seed'
  JOIN snippet s ON ts.snippet_id = s.id
  WHERE t.phase = 'build';
  ```

### 2. `00-learnings.sqlite` (Institutional Memory)
The agent's immune system.
- **Schema**: `learning` (decision, constraint, pattern, pitfall).
- **Usage**: Queried before execution. Injects rules like `uv only; no poetry/pipenv` or `pyright standard mode`. Blocks architectural regressions.

### 3. `02-tutorial.sqlite` (Verification Matrix)
Playbooks and executable assertions.
- **Schema**: `track` -> `step` (kind: `shell`, `http`, `sse`, `sql`, `python`, `note`, `assert`) -> `observation`.
- **Usage**: Defines procedural verification paths. Agents execute steps sequentially, capturing outcomes in `observation` (`pass`, `fail`, `warn`). Replaces brittle bash scripts with structured state-machines.

### 4. `02-tasks.sqlite` (Mutable State Ledger)
Transient state tracking.
- **Schema**: `task(id, cycle, title, status, notes)`
- **Usage**: Mutated by the agent (`pending` -> `in_progress` -> `done`). Isolated from the HTN specification to preserve immutability of the core design.

## Walkthrough: Agent Execution Loop

1. **Hydrate Constraints**:
   ```sql
   SELECT title, implications FROM learning WHERE kind IN ('constraint', 'pitfall');
   ```
2. **Resolve DAG (Find next unblocked leaf)**:
   ```sql
   SELECT id, wbs, target_path, target_symbol
   FROM task_outline
   WHERE phase = 'build'
     AND id NOT IN (SELECT after_task_id FROM task_dep WHERE kind='blocks');
   ```
3. **Inject Code Templates**:
   ```sql
   SELECT body FROM snippet WHERE id IN (SELECT snippet_id FROM task_snippet WHERE task_id='c2s01');
   ```
4. **Verify**:
   ```sql
   SELECT kind, action, expect_text FROM step WHERE track_id='tr_boot' ORDER BY ord;
   -- e.g. Executing: `docker run --name pg ...` -> Asserting expected output.
   ```

## Architecture Map

```mermaid
erDiagram
    CYCLE ||--o{ TASK : contains
    TASK ||--o{ TASK_DEP : blocked_by/verifies
    TASK ||--o{ TASK_SNIPPET : seeded_by
    TASK_SNIPPET }o--|| SNIPPET : references
    TASK ||--o| SOURCE_SPAN : targets
    TRACK ||--o{ STEP : dictates
    STEP ||--o| SOURCE_REF : grounds_to
    LEARNING ||--o{ CYCLE : informs
```

## Consequences
- **Positive**: Absolute determinism. Agents execute perfect dependency graphs without hallucinating order-of-operations.
- **Positive**: SQL provides zero-cost relational slicing. Agents pull *only* the context needed for a specific `target_symbol`, avoiding token-limit blowouts.
- **Negative**: Human authoring friction. Specs require DB inserts rather than free-text markdown editing, necessitating CLI generator tools.