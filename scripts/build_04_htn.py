from __future__ import annotations

import re
import sqlite3
from itertools import pairwise
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "spec-0/04-spec.md"
PRIME = ROOT / "spec-0/04-prime.sqlite"
OUT = ROOT / "spec-0/04-htn.sqlite"


def task(
    *,
    task_id: str,
    cycle_id: str,
    parent_id: str | None,
    ord_: int,
    wbs: str,
    kind: str,
    title: str,
    why: str,
    do_text: str,
    deliverable: str,
    done_text: str,
    target_path: str,
    target_symbol: str,
    target_lines: str,
    anti_pattern: str,
    phase: str,
) -> dict[str, str | int | None]:
    return {
        "id": task_id,
        "cycle_id": cycle_id,
        "parent_id": parent_id,
        "ord": ord_,
        "wbs": wbs,
        "kind": kind,
        "title": title,
        "why": why,
        "do_text": do_text,
        "deliverable": deliverable,
        "done_text": done_text,
        "target_path": target_path,
        "target_symbol": target_symbol,
        "target_lines": target_lines,
        "anti_pattern": anti_pattern,
        "phase": phase,
    }


def extract_spec_snippets() -> tuple[
    list[dict[str, str | int]], list[tuple[str, str, str, str, int, int, str]]
]:
    lines = SPEC.read_text(encoding="utf-8").splitlines()
    heading_re = re.compile(r"^\[(S|P)(\d+)\]\s+(.+)$")

    snippets: list[dict[str, str | int]] = []
    spans: list[tuple[str, str, str, str, int, int, str]] = []
    ord_ = 1

    i = 0
    while i < len(lines):
        m = heading_re.match(lines[i])
        if not m:
            i += 1
            continue

        tag = m.group(1).upper()
        num = int(m.group(2))
        title = m.group(3).strip()
        section_start = i

        j = i + 1
        while j < len(lines) and not heading_re.match(lines[j]):
            j += 1

        k = i + 1
        fence_idx = 0
        while k < j:
            if not lines[k].startswith("```"):
                k += 1
                continue
            lang = lines[k][3:].strip() or "txt"
            body_start = k + 1
            q = body_start
            while q < j and not lines[q].startswith("```"):
                q += 1
            if q >= j:
                break

            suffix = "" if fence_idx == 0 else chr(ord("a") + fence_idx)
            sid = f"{tag.lower()}{num:02d}{suffix}"
            span_id = f"tpl_{sid}"
            body = "\n".join(lines[body_start:q]).strip("\n")
            note = title if fence_idx == 0 else f"{title} [{fence_idx + 1}]"
            instruction = title.split("(")[0].strip()
            track = "C6" if tag == "S" else "C7"
            symbol = f"[{tag}{num}] {note}"

            snippets.append(
                {
                    "id": sid,
                    "ord": ord_,
                    "track": track,
                    "title": note,
                    "instruction": instruction,
                    "lang": lang,
                    "body": body,
                    "source_span_id": span_id,
                }
            )
            spans.append(
                (
                    span_id,
                    str(SPEC.relative_to(ROOT)),
                    symbol,
                    "snippet",
                    section_start + 1,
                    q + 1,
                    "spec template",
                )
            )
            ord_ += 1
            fence_idx += 1
            k = q + 1

        i = j

    # C6 backend-gap snippets (spec has no backend codegen templates for these seams).
    backend_snippets = [
        (
            "b01",
            "C6",
            "Runs list contract",
            "Define list req/resp; additive fields only.",
            "py",
            """class RunListQuery(ContractModel):
    status: tuple[RunStatus, ...] = ()
    q: str | None = None
    cursor: str | None = None
    limit: int = 50

class RunListView(ContractModel):
    items: tuple[RunListItem, ...]
    next_cursor: str | None = None""",
        ),
        (
            "b02",
            "C6",
            "RunRepo list SQL",
            "Single query, stable sort, cursor seek.",
            "py",
            """stmt = (
    select(RunRow, StepRow)
    .outerjoin(StepRow, and_(StepRow.run_id == RunRow.run_id, StepRow.step_idx == subq_last_idx))
    .order_by(RunRow.created_at.desc(), RunRow.run_id.desc())
    .limit(limit + 1)
)""",
        ),
        (
            "b03",
            "C6",
            "Step detail route",
            "Expose /runs/{run_id}/steps/{step_idx} detail.",
            "py",
            """@router.get("/{run_id}/steps/{step_idx}", response_model=StepDetailView)
async def get_step_detail(run_id: str, step_idx: int, store: StepRepo = Depends(get_step_store)):
    res = await uc_get_step_detail.get_step_detail(store, run_id, step_idx)
    if res is None: raise HTTPException(status_code=404, detail="step not found")
    if isinstance(res, Err): raise HTTPException(status_code=500, detail=res.msg)
    return res""",
        ),
        (
            "b04",
            "C6",
            "Trace content route",
            "Return trace body JSON, not file URI only.",
            "py",
            """@router.get("/{run_id}/trace/content", response_model=TraceView)
async def admin_get_trace_content(run_id: str, ...):
    trace = await load_run_trace(run_id, ...)
    if isinstance(trace, Err): raise HTTPException(status_code=500, detail=trace.msg)
    return trace""",
        ),
        (
            "b05",
            "C6",
            "SSE resume alias",
            "Accept query last_event_id; prefer Last-Event-ID header.",
            "py",
            """resume = request.headers.get("Last-Event-ID")
if resume is None:
    resume = request.query_params.get("last_event_id")""",
        ),
        (
            "b06",
            "C6",
            "OpenAPI refresh",
            "Regenerate snapshot after contract/route drift.",
            "sh",
            """uv run python -c "import json; from fastapi.testclient import TestClient; from api.main import create_app; app=create_app(); c=TestClient(app); open('tests/snapshots/openapi.json','w').write(json.dumps(c.get('/openapi.json').json(), indent=2))\"""",
        ),
    ]

    for sid, track, title, instruction, lang, body in backend_snippets:
        span_id = f"tpl_{sid}"
        snippets.append(
            {
                "id": sid,
                "ord": ord_,
                "track": track,
                "title": title,
                "instruction": instruction,
                "lang": lang,
                "body": body,
                "source_span_id": span_id,
            }
        )
        spans.append(
            (
                span_id,
                str(OUT.relative_to(ROOT)),
                title,
                "snippet",
                1,
                1,
                "htn backend template",
            )
        )
        ord_ += 1

    return snippets, spans


def main() -> None:
    if OUT.exists():
        OUT.unlink()

    db = sqlite3.connect(OUT)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(
        """
        CREATE TABLE meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        ) STRICT;

        CREATE TABLE source_span (
            id TEXT PRIMARY KEY,
            path TEXT NOT NULL,
            symbol TEXT NOT NULL,
            kind TEXT NOT NULL,
            start_line INTEGER NOT NULL,
            end_line INTEGER NOT NULL,
            note TEXT NOT NULL
        ) STRICT;

        CREATE TABLE cycle (
            id TEXT PRIMARY KEY,
            ord INTEGER NOT NULL UNIQUE,
            code TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL,
            outcome TEXT NOT NULL,
            scope TEXT NOT NULL,
            anti_scope TEXT NOT NULL,
            entry_gate TEXT NOT NULL,
            exit_gate TEXT NOT NULL,
            architecture_note TEXT NOT NULL
        ) STRICT;

        CREATE TABLE task (
            id TEXT PRIMARY KEY,
            cycle_id TEXT NOT NULL REFERENCES cycle(id),
            parent_id TEXT REFERENCES task(id),
            ord INTEGER NOT NULL,
            wbs TEXT NOT NULL UNIQUE,
            kind TEXT NOT NULL CHECK (kind IN ('epic','task','subtask','gate')),
            title TEXT NOT NULL,
            why TEXT NOT NULL,
            do_text TEXT NOT NULL,
            deliverable TEXT NOT NULL,
            done_text TEXT NOT NULL,
            target_path TEXT NOT NULL,
            target_symbol TEXT NOT NULL,
            target_lines TEXT NOT NULL,
            anti_pattern TEXT NOT NULL,
            phase TEXT NOT NULL CHECK (phase IN ('plan','build','verify','harden'))
        ) STRICT;

        CREATE INDEX task_cycle_parent_ord_idx ON task(cycle_id, parent_id, ord);

        CREATE TABLE task_dep (
            id TEXT PRIMARY KEY,
            before_task_id TEXT NOT NULL REFERENCES task(id),
            after_task_id TEXT NOT NULL REFERENCES task(id),
            kind TEXT NOT NULL CHECK (kind IN ('blocks','enables','verifies')),
            why TEXT NOT NULL,
            UNIQUE(before_task_id, after_task_id, kind)
        ) STRICT;

        CREATE TABLE task_source (
            task_id TEXT NOT NULL REFERENCES task(id),
            source_span_id TEXT NOT NULL REFERENCES source_span(id),
            role TEXT NOT NULL CHECK (role IN ('mandate','guardrail','rationale','verify','defer')),
            PRIMARY KEY(task_id, source_span_id, role)
        ) STRICT;

        CREATE TABLE snippet (
            id TEXT PRIMARY KEY,
            ord INTEGER NOT NULL UNIQUE,
            track TEXT NOT NULL,
            title TEXT NOT NULL,
            instruction TEXT NOT NULL,
            lang TEXT NOT NULL,
            body TEXT NOT NULL,
            source_span_id TEXT REFERENCES source_span(id)
        ) STRICT;

        CREATE TABLE task_snippet (
            task_id TEXT NOT NULL REFERENCES task(id),
            snippet_id TEXT NOT NULL REFERENCES snippet(id),
            role TEXT NOT NULL CHECK (role IN ('seed','ref','gate')),
            PRIMARY KEY(task_id, snippet_id, role)
        ) STRICT;

        CREATE TABLE cycle_gate (
            id TEXT PRIMARY KEY,
            cycle_id TEXT NOT NULL REFERENCES cycle(id),
            ord INTEGER NOT NULL,
            title TEXT NOT NULL,
            check_text TEXT NOT NULL,
            UNIQUE(cycle_id, ord)
        ) STRICT;

        CREATE VIEW task_outline AS
        WITH RECURSIVE tree AS (
            SELECT
                t.id,
                t.cycle_id,
                t.parent_id,
                t.ord,
                t.wbs,
                t.title,
                t.phase,
                0 AS depth,
                printf('%02d.%02d', c.ord, t.ord) AS path
            FROM task AS t
            JOIN cycle AS c ON c.id = t.cycle_id
            WHERE t.parent_id IS NULL
            UNION ALL
            SELECT
                t.id,
                t.cycle_id,
                t.parent_id,
                t.ord,
                t.wbs,
                t.title,
                t.phase,
                tree.depth + 1 AS depth,
                tree.path || '.' || printf('%02d', t.ord) AS path
            FROM task AS t
            JOIN tree ON tree.id = t.parent_id
        )
        SELECT * FROM tree
        ORDER BY path;
        """
    )

    prime = sqlite3.connect(PRIME)
    prime.row_factory = sqlite3.Row
    prime_spans = prime.execute(
        "SELECT id,path,symbol,kind,start_line,end_line,note FROM source_span ORDER BY path,start_line"
    ).fetchall()
    prime_meta = {r["k"]: r["v"] for r in prime.execute("SELECT k,v FROM meta").fetchall()}
    prime.close()

    snippets, snippet_spans = extract_spec_snippets()

    source_spans = [
        (
            row["id"],
            row["path"],
            row["symbol"],
            row["kind"],
            int(row["start_line"]),
            int(row["end_line"]),
            row["note"],
        )
        for row in prime_spans
    ]
    source_spans.extend(snippet_spans)
    db.executemany(
        "INSERT INTO source_span(id,path,symbol,kind,start_line,end_line,note) VALUES (?,?,?,?,?,?,?)",
        source_spans,
    )

    cycles = [
        (
            "c6a",
            1,
            "C6A",
            "Backend Console API Delta",
            "Run list/detail/trace-content APIs close all UI blockers.",
            "contracts/api + repo SQL + runtime usecases + routes + snapshot.",
            "No DBOS/ledger doctrine changes.",
            "OpenAPI lacks /runs list, step detail, trace body.",
            "Typed endpoints shipped; openapi + api tests green.",
            "Routes stay thin; runtime holds transforms; infra holds SQL.",
        ),
        (
            "c6b",
            2,
            "C6B",
            "UI Substrate + Typed Client",
            "ui/ workspace boots with strict TS + generated hooks only.",
            "Next App Router, shadcn, TanStack Query, Orval, providers.",
            "No hand-written fetch/cache layers.",
            "C6A endpoints exist in OpenAPI snapshot.",
            "pnpm dev + pnpm gen:api deterministic.",
            "Client-only server-state; URL is state source.",
        ),
        (
            "c6c",
            3,
            "C6C",
            "Console UX Core",
            "Runs list + run detail + timeline + inspector + diff are usable.",
            "Dense list, 3-pane detail, JSON viewer, replay/diff tabs.",
            "No bespoke design-system fork; reuse shadcn stack.",
            "C6B scaffold + typed client stable.",
            "Deep-linkable UX works on empty/1/10k states.",
            "Composable panes/lists; adapters isolate API shapes.",
        ),
        (
            "c6d",
            4,
            "C6D",
            "Live SSE + QA + CI",
            "Live updates, reconnect, tests, and CI lanes make C6 shippable.",
            "SSE reducers, MSW, unit/integration/e2e, perf/lighthouse, workflow.",
            "No test-only forks of runtime semantics.",
            "C6C features rendered from real/typed data.",
            "C6 verification checklist passes end-to-end.",
            "Cache updates via QueryClient; render loops stay pure.",
        ),
        (
            "c7a",
            5,
            "C7A",
            "Packaging Foundation",
            "Tiny core packaging exists with extras and compatibility shims.",
            "packages/* topology, hatchling builds, uv workspace/extras/scripts.",
            "No big-bang rename; keep qyrox compatibility layer.",
            "C6 shipped; kernel guards intact.",
            "core-alone imports clean; build/install matrix passes.",
            "Aggressive wrap/re-export of existing seams; minimal rewrites.",
        ),
        (
            "c7b",
            6,
            "C7B",
            "SPI + Plugin Ecosystem",
            "Entry-point discovery + optional providers work with strict SPI.",
            "4 SPI interfaces, loader, providers wrappers, CLI plugin ops.",
            "No hidden global registries/service discovery.",
            "C7A package skeleton exists.",
            "Duplicate plugin ids fail-fast; extras matrix healthy.",
            "Ports/protocols map directly; adapters remain testable seams.",
        ),
        (
            "c7c",
            7,
            "C7C",
            "Copier Template + Freeze Policy",
            "Template is product: copy/update/regenerate and release gates pass.",
            "copier.yml, golden-path scaffold, regen tests, API freeze docs.",
            "No drifting cookiecutter-like scaffolds.",
            "C7B plugin runtime stable.",
            "C7 verification checklist passes fully.",
            "Stable public API is explicit; experimental paths isolated.",
        ),
    ]
    db.executemany(
        """
        INSERT INTO cycle(
            id,ord,code,title,outcome,scope,anti_scope,entry_gate,exit_gate,architecture_note
        ) VALUES (?,?,?,?,?,?,?,?,?,?)
        """,
        cycles,
    )

    tasks = [
        # C6A
        task(
            task_id="c6a_01",
            cycle_id="c6a",
            parent_id=None,
            ord_=1,
            wbs="C6A.01",
            kind="epic",
            title="Close backend API gaps that block C6 console",
            why="Prime flags missing list/detail/trace-content surfaces.",
            do_text="Implement minimal backend delta first; preserve all kernel invariants.",
            deliverable="Backend can power console without mock-only fallbacks.",
            done_text="UI can query runs list/detail/live/diff from typed API.",
            target_path="api/routes",
            target_symbol="runs|steps|runs_admin|events",
            target_lines="runs:27-77;steps:14-22;admin:46-105;events:16-56",
            anti_pattern="No large rewrite of DBOS/workflow stack.",
            phase="plan",
        ),
        task(
            task_id="c6a_02",
            cycle_id="c6a",
            parent_id="c6a_01",
            ord_=1,
            wbs="C6A.01.01",
            kind="task",
            title="Expand contracts for run list, step detail, trace body",
            why="Current contracts expose only minimal run/step summaries.",
            do_text="Add additive transport models in contracts/api.py; preserve existing fields and response models.",
            deliverable="RunListQuery/View + StepDetailView + TraceContentView contracts.",
            done_text="OpenAPI includes new schemas; old callers remain valid.",
            target_path="contracts/api.py",
            target_symbol="RunListItem|StepView|TraceExportResponse (+new classes)",
            target_lines="10-82",
            anti_pattern="No direct model_validate/model_dump outside codec seam.",
            phase="build",
        ),
        task(
            task_id="c6a_03",
            cycle_id="c6a",
            parent_id="c6a_01",
            ord_=2,
            wbs="C6A.01.02",
            kind="task",
            title="Add RunRepo.list_runs with filter + cursor + last-step summary",
            why="Runs table UX needs fast dense summaries and pagination.",
            do_text="Implement single-query listing with stable ordering; include created_at/status/last step/duration hints.",
            deliverable="RunRepo list API returning deterministic page shape.",
            done_text="10k runs query path avoids N+1; cursor order stable.",
            target_path="infra/repos/run_repo.py",
            target_symbol="RunRepo (+list_runs)",
            target_lines="15-68",
            anti_pattern="No per-row follow-up queries from route layer.",
            phase="build",
        ),
        task(
            task_id="c6a_04",
            cycle_id="c6a",
            parent_id="c6a_01",
            ord_=3,
            wbs="C6A.01.03",
            kind="task",
            title="Add StepRepo detail accessor and paged list helper",
            why="Deep-link step inspector requires per-step payload endpoint.",
            do_text="Add get_step_row(run_id, step_idx) and optional paged list helper; keep append-only repo contract.",
            deliverable="StepRepo detail methods for route/usecase reuse.",
            done_text="Step detail can be fetched independently with timing+envelopes.",
            target_path="infra/repos/step_repo.py",
            target_symbol="StepRepo (+get_step_row/list_steps_paged)",
            target_lines="16-101",
            anti_pattern="No mutable step update API introduction.",
            phase="build",
        ),
        task(
            task_id="c6a_05",
            cycle_id="c6a",
            parent_id="c6a_01",
            ord_=4,
            wbs="C6A.01.04",
            kind="task",
            title="Add runtime usecases: list_runs, get_step_detail, get_trace_content",
            why="Keep api routes orchestration-thin and testable.",
            do_text="Implement pure/typed usecases in runtime/usecases and adapt stores only through ports.",
            deliverable="Dedicated usecase modules and unit tests.",
            done_text="Routes delegate 1 call/usecase; no inline business transforms.",
            target_path="runtime/usecases",
            target_symbol="new modules list_runs|get_step_detail|get_trace_content",
            target_lines="new",
            anti_pattern="No infra imports from runtime (DAG break).",
            phase="build",
        ),
        task(
            task_id="c6a_06",
            cycle_id="c6a",
            parent_id="c6a_01",
            ord_=5,
            wbs="C6A.01.05",
            kind="task",
            title="Add GET /runs list route with filter/cursor query model",
            why="C6 route map starts at /runs list; backend currently missing.",
            do_text="Wire query params -> contract -> runtime usecase; map Err kinds to fail-closed HTTP.",
            deliverable="GET /runs endpoint in api/routes/runs.py.",
            done_text="OpenAPI exposes /runs list and typed params.",
            target_path="api/routes/runs.py",
            target_symbol="router.get('/runs' list handler)",
            target_lines="27-77 (+new handler)",
            anti_pattern="No route-local SQL or untyped dict responses.",
            phase="build",
        ),
        task(
            task_id="c6a_07",
            cycle_id="c6a",
            parent_id="c6a_01",
            ord_=6,
            wbs="C6A.01.06",
            kind="task",
            title="Add GET /runs/{run_id}/steps/{step_idx} detail route",
            why="Spec mandates nested deep-link for selected step.",
            do_text="Expose step detail endpoint beside list endpoint; 404 for missing step, 500 for Err.",
            deliverable="Step detail route and response model.",
            done_text="UI can fetch one step payload without full list reload.",
            target_path="api/routes/steps.py",
            target_symbol="router (+detail handler)",
            target_lines="11-22 (+new handler)",
            anti_pattern="No overload of list endpoint with hidden shape switches.",
            phase="build",
        ),
        task(
            task_id="c6a_08",
            cycle_id="c6a",
            parent_id="c6a_01",
            ord_=7,
            wbs="C6A.01.07",
            kind="task",
            title="Add trace-content route for browser-readable trace JSON",
            why="Current trace API returns file URI only; browser cannot read local file: URI.",
            do_text="Keep existing export route; add read route returning TraceView/trace entries for run id.",
            deliverable="GET /admin/runs/{run_id}/trace/content endpoint.",
            done_text="UI tabs can render tools/artifacts/eval from backend trace payload.",
            target_path="api/routes/runs_admin.py",
            target_symbol="admin_export_trace (+trace content handler)",
            target_lines="90-105 (+new handler)",
            anti_pattern="No frontend-side file URI dereference hacks.",
            phase="build",
        ),
        task(
            task_id="c6a_09",
            cycle_id="c6a",
            parent_id="c6a_01",
            ord_=8,
            wbs="C6A.01.08",
            kind="task",
            title="Add SSE resume alias (query last_event_id -> Last-Event-ID)",
            why="Spec text says param; backend currently reads header only.",
            do_text="Accept both forms; header wins; preserve seq-based replay semantics.",
            deliverable="Backward-compatible resume parsing in events route/usecase.",
            done_text="Reconnect works for EventSource clients with either resume style.",
            target_path="api/routes/events.py",
            target_symbol="stream_run_events",
            target_lines="30-56",
            anti_pattern="No timestamp resume regression.",
            phase="build",
        ),
        task(
            task_id="c6a_10",
            cycle_id="c6a",
            parent_id="c6a_01",
            ord_=9,
            wbs="C6A.01.09",
            kind="gate",
            title="Gate: OpenAPI + API integration pass on new surfaces",
            why="Generated UI client and typed hooks depend on deterministic schema.",
            do_text="Update snapshot intentionally; add/extend integration tests for runs list, step detail, trace content, SSE resume alias.",
            deliverable="Green tests + intentional openapi diff only.",
            done_text="No accidental API drift remains.",
            target_path="tests/e2e/test_openapi.py",
            target_symbol="test_openapi_snapshot",
            target_lines="21-30",
            anti_pattern="No undocumented contract changes.",
            phase="verify",
        ),
        task(
            task_id="c6a_11",
            cycle_id="c6a",
            parent_id="c6a_01",
            ord_=10,
            wbs="C6A.01.10",
            kind="gate",
            title="Gate: kernel invariants unchanged after backend delta",
            why="C6 scope must not fracture DAG/codec/DBOS semantics.",
            do_text="Run import-layer, codec AST gate, run-route fail-closed tests; verify phase3 500 invariant still enforced.",
            deliverable="Kernel regression suite remains green.",
            done_text="C6A deemed safe for UI consumption.",
            target_path="tests/unit",
            target_symbol="test_import_layers|test_codec + test_runs phase3",
            target_lines="mixed",
            anti_pattern="No convenience bypass of doctrine rules.",
            phase="harden",
        ),
        # C6B
        task(
            task_id="c6b_01",
            cycle_id="c6b",
            parent_id=None,
            ord_=1,
            wbs="C6B.01",
            kind="epic",
            title="Bootstrap ui workspace with strict typed client pipeline",
            why="Frontend substrate currently absent.",
            do_text="Stand up Next/shadcn/query/orval stack with deterministic generation and strict TS.",
            deliverable="Usable ui/ workspace with generated API hooks.",
            done_text="No manual fetch code path exists.",
            target_path="ui/",
            target_symbol="workspace bootstrap",
            target_lines="new",
            anti_pattern="No ad-hoc JS app outside typed toolchain.",
            phase="plan",
        ),
        task(
            task_id="c6b_02",
            cycle_id="c6b",
            parent_id="c6b_01",
            ord_=1,
            wbs="C6B.01.01",
            kind="task",
            title="Create Next App Router project + shadcn baseline components",
            why="Spec hard-constraints lock stack and component system.",
            do_text="Run S1/S2/S3/S4 templates; keep code-in-repo shadcn components only.",
            deliverable="ui app compiles with baseline component inventory.",
            done_text="App boots with Tailwind + shadcn + Query deps installed.",
            target_path="ui/",
            target_symbol="app bootstrap + components/ui/*",
            target_lines="new",
            anti_pattern="No external component-library runtime dependency drift.",
            phase="build",
        ),
        task(
            task_id="c6b_03",
            cycle_id="c6b",
            parent_id="c6b_01",
            ord_=2,
            wbs="C6B.01.02",
            kind="task",
            title="Enforce strict TS compile policy",
            why="Console state logic is contract-dense; weak TS leaks runtime bugs.",
            do_text="Set strict/noUncheckedIndexedAccess/exactOptionalPropertyTypes/verbatimModuleSyntax.",
            deliverable="tsconfig policy locked.",
            done_text="Type-check catches nullable/indexed payload errors early.",
            target_path="ui/tsconfig.json",
            target_symbol="compilerOptions",
            target_lines="new",
            anti_pattern="No any-heavy suppression policy.",
            phase="build",
        ),
        task(
            task_id="c6b_04",
            cycle_id="c6b",
            parent_id="c6b_01",
            ord_=3,
            wbs="C6B.01.03",
            kind="task",
            title="Wire Providers boundary (QueryClient + Toaster + theme)",
            why="App Router defaults server components; hooks need client boundary.",
            do_text="Implement providers.tsx and root layout wiring; keep query client singleton per browser session.",
            deliverable="providers boundary active across all app routes.",
            done_text="Client hooks run safely; global toasts/theme available.",
            target_path="ui/src/app",
            target_symbol="providers.tsx|layout.tsx",
            target_lines="new",
            anti_pattern="No mixed server-fetch plus client-query split brain.",
            phase="build",
        ),
        task(
            task_id="c6b_05",
            cycle_id="c6b",
            parent_id="c6b_01",
            ord_=4,
            wbs="C6B.01.04",
            kind="task",
            title="Set Orval codegen pinned to committed OpenAPI snapshot",
            why="CI determinism requires stable schema input.",
            do_text="Configure orval fetch client + react-query hooks + msw output; source target from tests/snapshots/openapi.json.",
            deliverable="gen:api + gen:api:watch scripts and generated client folder.",
            done_text="Re-running gen yields clean git diff when API unchanged.",
            target_path="ui/orval.config.ts",
            target_symbol="defineConfig(api)",
            target_lines="new",
            anti_pattern="No live-schema pull during CI generation.",
            phase="build",
        ),
        task(
            task_id="c6b_06",
            cycle_id="c6b",
            parent_id="c6b_01",
            ord_=5,
            wbs="C6B.01.05",
            kind="task",
            title="Create query-key factory + thin generated-hook adapters",
            why="Prevent key drift between generated hooks and invalidation logic.",
            do_text="Define qk.* canonical keys; wrap Orval hooks with minimal typed adapter layer.",
            deliverable="ui/src/lib/qk.ts + adapters module.",
            done_text="No inline array query keys in screen components.",
            target_path="ui/src/lib",
            target_symbol="qk.ts + api adapters",
            target_lines="new",
            anti_pattern="No direct invalidateQueries() without keys.",
            phase="build",
        ),
        task(
            task_id="c6b_07",
            cycle_id="c6b",
            parent_id="c6b_01",
            ord_=6,
            wbs="C6B.01.06",
            kind="task",
            title="Create route skeletons for /runs and /runs/[runId]",
            why="C6 route map must be explicit before feature layering.",
            do_text="Create typed page shells and shared layout primitives for list/detail screens.",
            deliverable="App Router pages compile with placeholder screens.",
            done_text="Base navigation works and is permalink-ready.",
            target_path="ui/src/app/runs",
            target_symbol="page.tsx + [runId]/page.tsx",
            target_lines="new",
            anti_pattern="No pages-router fallback.",
            phase="build",
        ),
        task(
            task_id="c6b_08",
            cycle_id="c6b",
            parent_id="c6b_01",
            ord_=7,
            wbs="C6B.01.07",
            kind="task",
            title="Add repo hygiene for Node artifacts and UI commands",
            why="Current root ignores/Makefile are python-only.",
            do_text="Add node/.next/pnpm ignores; add make targets for ui-dev/ui-test/ui-gen and docs for prerequisites.",
            deliverable="Clean git status + discoverable UI commands.",
            done_text="No accidental node artifact commits.",
            target_path=".gitignore|Makefile",
            target_symbol="ignore entries + new targets",
            target_lines=".gitignore:1-14;Makefile:1-27",
            anti_pattern="No hidden local-only scripts without CI parity.",
            phase="build",
        ),
        task(
            task_id="c6b_09",
            cycle_id="c6b",
            parent_id="c6b_01",
            ord_=8,
            wbs="C6B.01.08",
            kind="gate",
            title="Gate: ui boot + deterministic api generation",
            why="C6C work should start only on stable substrate.",
            do_text="Run pnpm dev sanity and gen:api repeatability check; assert no red console on /runs shell.",
            deliverable="Stable scaffold baseline.",
            done_text="C6B exits with reproducible client generation.",
            target_path="ui/package.json",
            target_symbol="scripts gen:api|gen:api:watch|dev",
            target_lines="new",
            anti_pattern="No merge of unstable scaffold.",
            phase="verify",
        ),
        # C6C
        task(
            task_id="c6c_01",
            cycle_id="c6c",
            parent_id=None,
            ord_=1,
            wbs="C6C.01",
            kind="epic",
            title="Implement core console UX surfaces",
            why="C6 value is UX depth, not scaffold completeness.",
            do_text="Ship list/detail/timeline/inspector/diff/replay tabs using typed data and URL-state.",
            deliverable="Operator-grade console flows.",
            done_text="Primary run-debug workflows no longer require CLI-only path.",
            target_path="ui/src",
            target_symbol="runs screens + components",
            target_lines="new",
            anti_pattern="No hidden state that breaks permalinks.",
            phase="plan",
        ),
        task(
            task_id="c6c_02",
            cycle_id="c6c",
            parent_id="c6c_01",
            ord_=1,
            wbs="C6C.01.01",
            kind="task",
            title="Build dense runs list with filters, infinite query, virtualization",
            why="List is entrypoint; must stay fast on large datasets.",
            do_text="Render status/started/duration/agent/cost/tags/last-step; keyboard jump via command palette.",
            deliverable="/runs screen with virtualized table and URL-backed filters.",
            done_text="10k rows remain responsive; row -> detail navigation stable.",
            target_path="ui/src/app/runs",
            target_symbol="RunsScreen + hooks",
            target_lines="new",
            anti_pattern="No client-side full dataset materialization.",
            phase="build",
        ),
        task(
            task_id="c6c_03",
            cycle_id="c6c",
            parent_id="c6c_01",
            ord_=2,
            wbs="C6C.01.02",
            kind="task",
            title="Build run detail 3-pane shell with URL-driven tab/step selection",
            why="Spec requires permalinkable selection and pane workflow.",
            do_text="Use shadcn resizable panels; read/write tab/step/inspector mode via search params only.",
            deliverable="/runs/[runId] shell with tabs and nested step focus.",
            done_text="Reload/deep-link restores exact UI state.",
            target_path="ui/src/app/runs/[runId]",
            target_symbol="RunScreen + url state helpers",
            target_lines="new",
            anti_pattern="No ephemeral local selection state as source of truth.",
            phase="build",
        ),
        task(
            task_id="c6c_04",
            cycle_id="c6c",
            parent_id="c6c_01",
            ord_=3,
            wbs="C6C.01.03",
            kind="task",
            title="Implement step timeline lane classifier + grouped step list",
            why="Event payload typing is generic; UI must classify deterministically.",
            do_text="Map event.type prefixes to lanes (model/token/tool/step/state); group and badge retries/errors.",
            deliverable="Readable middle-lane timeline and left step-group list.",
            done_text="Operators can isolate noisy token stream by toggle.",
            target_path="ui/src/features/runs/timeline",
            target_symbol="lane classifier + timeline renderer",
            target_lines="new",
            anti_pattern="No regex spaghetti in render function bodies.",
            phase="build",
        ),
        task(
            task_id="c6c_05",
            cycle_id="c6c",
            parent_id="c6c_01",
            ord_=4,
            wbs="C6C.01.04",
            kind="task",
            title="Implement inspector with rendered/raw toggle + searchable JSON tree",
            why="Contracts-first debugging needs readable + exact views.",
            do_text="Embed JSON viewer with collapse/search/copy-path; highlight schema markers and error.kind.",
            deliverable="Inspector pane for step/event/artifact payloads.",
            done_text="Operator can pivot from rendered summary to raw payload instantly.",
            target_path="ui/src/features/runs/inspector",
            target_symbol="InspectorPanel",
            target_lines="new",
            anti_pattern="No lossy pretty-print that drops keys/types.",
            phase="build",
        ),
        task(
            task_id="c6c_06",
            cycle_id="c6c",
            parent_id="c6c_01",
            ord_=5,
            wbs="C6C.01.05",
            kind="task",
            title="Implement A/B diff tab for run/step/tool payloads",
            why="Replay compare is mandatory console capability.",
            do_text="Select baseline run/step, compute JSON delta, render summary stats + expandable tree diff.",
            deliverable="Replay/Diff tab with same-run empty-diff behavior.",
            done_text="Changed fields clearly highlighted and copyable.",
            target_path="ui/src/features/runs/diff",
            target_symbol="DiffPanel + selectors",
            target_lines="new",
            anti_pattern="No text-only diff without structure semantics.",
            phase="build",
        ),
        task(
            task_id="c6c_07",
            cycle_id="c6c",
            parent_id="c6c_01",
            ord_=6,
            wbs="C6C.01.06",
            kind="task",
            title="Wire replay/fork actions to existing admin APIs",
            why="Backend replay/fork already exists; UI should reuse not reinvent.",
            do_text="Add action bar invoking admin replay/fork; map typed errors to toasts; refresh affected queries by key.",
            deliverable="Replay/Diff workflow actionable in UI.",
            done_text="User can replay/fork from console without CLI fallback.",
            target_path="ui/src/features/runs/actions",
            target_symbol="ReplayForkActions",
            target_lines="new",
            anti_pattern="No duplicate replay logic outside API calls.",
            phase="build",
        ),
        task(
            task_id="c6c_08",
            cycle_id="c6c",
            parent_id="c6c_01",
            ord_=7,
            wbs="C6C.01.07",
            kind="task",
            title="Populate Tools/Artifacts/Eval tabs from trace+artifact payloads",
            why="Artifacts already persist typed call records; reuse immediately.",
            do_text="Render model/tool/mcp/eval sections from trace content + artifact records with lazy panel loading.",
            deliverable="Detail tabs fully data-backed.",
            done_text="No mock placeholders in core tabs.",
            target_path="ui/src/features/runs/tabs",
            target_symbol="ToolsTab|ArtifactsTab|EvalTab",
            target_lines="new",
            anti_pattern="No parallel blob subsystem for UI.",
            phase="build",
        ),
        task(
            task_id="c6c_09",
            cycle_id="c6c",
            parent_id="c6c_01",
            ord_=8,
            wbs="C6C.01.08",
            kind="gate",
            title="Gate: empty/1/10k data states + deep-link restore",
            why="Spec ship-gate explicitly requires these UX states.",
            do_text="Test empty-state UX, single run, high-step-count virtualization, and URL state restoration.",
            deliverable="C6C UX acceptance checks pass.",
            done_text="Core console deemed functionally complete.",
            target_path="ui/src/app/runs",
            target_symbol="runs + run detail screens",
            target_lines="new",
            anti_pattern="No optimistic assumptions about data presence.",
            phase="verify",
        ),
        # C6D
        task(
            task_id="c6d_01",
            cycle_id="c6d",
            parent_id=None,
            ord_=1,
            wbs="C6D.01",
            kind="epic",
            title="Operationalize live mode, tests, and delivery gates for C6",
            why="UI feature completeness without reliability gates is non-shippable.",
            do_text="Implement live SSE cache path + full JS test lanes + CI wiring + perf checks.",
            deliverable="C6 end-to-end confidence matrix.",
            done_text="C6 checklist can be signed off reproducibly.",
            target_path="ui/",
            target_symbol="live hooks + tests + workflows",
            target_lines="new",
            anti_pattern="No manual-only verification process.",
            phase="plan",
        ),
        task(
            task_id="c6d_02",
            cycle_id="c6d",
            parent_id="c6d_01",
            ord_=1,
            wbs="C6D.01.01",
            kind="task",
            title="Implement EventSource hook with resume + cache write-through",
            why="Live panel must update without render-loop churn.",
            do_text="Use Last-Event-ID resume; append events and selective step cache updates via queryClient.setQueryData.",
            deliverable="Stable live stream hook with reconnect behavior.",
            done_text="Server restarts mid-stream recover without duplicate events.",
            target_path="ui/src/features/runs/live",
            target_symbol="useRunEvents",
            target_lines="new",
            anti_pattern="No stateful event buffering outside query cache.",
            phase="build",
        ),
        task(
            task_id="c6d_03",
            cycle_id="c6d",
            parent_id="c6d_01",
            ord_=2,
            wbs="C6D.01.02",
            kind="task",
            title="Add MSW integration tests using Orval-generated handlers",
            why="UI must render without backend for deterministic integration tests.",
            do_text="Bootstrap MSW server from generated handlers; cover /runs and /runs/[runId] critical flows.",
            deliverable="MSW integration test suite.",
            done_text="Screens render in test mode with no live API dependency.",
            target_path="ui/src/test/msw",
            target_symbol="server + handler wiring",
            target_lines="new",
            anti_pattern="No handwritten mock payload drift.",
            phase="build",
        ),
        task(
            task_id="c6d_04",
            cycle_id="c6d",
            parent_id="c6d_01",
            ord_=3,
            wbs="C6D.01.03",
            kind="task",
            title="Add unit tests for query keys, reducers, URL parsers",
            why="These seams are high-fanout and regression-prone.",
            do_text="Unit-test qk factory, event reducer idempotency, and URL state parsing edge cases.",
            deliverable="Focused fast unit suite.",
            done_text="Key drift and reducer bugs fail fast pre-integration.",
            target_path="ui/src/lib",
            target_symbol="qk|reducers|url parsers tests",
            target_lines="new",
            anti_pattern="No reliance on broad snapshot tests only.",
            phase="build",
        ),
        task(
            task_id="c6d_05",
            cycle_id="c6d",
            parent_id="c6d_01",
            ord_=4,
            wbs="C6D.01.04",
            kind="task",
            title="Add Playwright e2e for fake run live->diff flow",
            why="Spec requires product-level end-to-end proof.",
            do_text="Script scenario: seed fake run, observe live stream, open diff tab, assert expected highlights.",
            deliverable="Playwright smoke e2e lane.",
            done_text="Critical operator flow validated in browser automation.",
            target_path="ui/tests/e2e",
            target_symbol="live_replay_diff.spec.ts",
            target_lines="new",
            anti_pattern="No brittle e2e depending on external provider APIs.",
            phase="build",
        ),
        task(
            task_id="c6d_06",
            cycle_id="c6d",
            parent_id="c6d_01",
            ord_=5,
            wbs="C6D.01.05",
            kind="task",
            title="Establish Lighthouse/perf baseline and virtualization budget checks",
            why="C6 gate demands no egregious layout shifts and list performance.",
            do_text="Collect baseline metrics for /runs and detail shell; assert virtualization keeps frame/render costs sane.",
            deliverable="Perf report + threshold checks.",
            done_text="No major CLS/perf regressions accepted.",
            target_path="ui/",
            target_symbol="perf scripts/config",
            target_lines="new",
            anti_pattern="No subjective perf sign-off without measured thresholds.",
            phase="build",
        ),
        task(
            task_id="c6d_07",
            cycle_id="c6d",
            parent_id="c6d_01",
            ord_=6,
            wbs="C6D.01.06",
            kind="task",
            title="Add CI workflow lane for Node/UI generation/tests",
            why="Repo currently has no GitHub workflows; python-only gates miss C6 regressions.",
            do_text="Create .github/workflows lane for pnpm install, gen:api, lint/test/e2e smoke; keep python gates intact.",
            deliverable="CI covers both Python and UI surfaces.",
            done_text="PRs fail on UI breakage deterministically.",
            target_path=".github/workflows",
            target_symbol="ci.yml (+ui job)",
            target_lines="new",
            anti_pattern="No local-only UI gate.",
            phase="build",
        ),
        task(
            task_id="c6d_08",
            cycle_id="c6d",
            parent_id="c6d_01",
            ord_=7,
            wbs="C6D.01.07",
            kind="gate",
            title="Gate: satisfy full C6 verification checklist",
            why="Explicit ship-gate in spec must be executable evidence.",
            do_text="Run/check all C6 verify items: boot speed, gen determinism, states, deep-links, SSE resume, diff correctness, MSW, lighthouse.",
            deliverable="C6 sign-off evidence bundle.",
            done_text="C6 declared shipped; C7 can proceed.",
            target_path="spec-0/04-spec.md",
            target_symbol="C6 VERIFICATION CHECKLIST",
            target_lines="93-104",
            anti_pattern="No checklist item left implicit.",
            phase="harden",
        ),
        # C7A
        task(
            task_id="c7a_01",
            cycle_id="c7a",
            parent_id=None,
            ord_=1,
            wbs="C7A.01",
            kind="epic",
            title="Build tiny-core packaging foundation with compatibility",
            why="Spec requires package topology + extras without kernel fracture.",
            do_text="Introduce packages/* and build metadata while preserving current runtime behavior via shims.",
            deliverable="Installable core package skeleton.",
            done_text="Core imports without optional deps.",
            target_path="packages/",
            target_symbol="core/providers/template layout",
            target_lines="new",
            anti_pattern="No big-bang rename breaking existing imports/tests.",
            phase="plan",
        ),
        task(
            task_id="c7a_02",
            cycle_id="c7a",
            parent_id="c7a_01",
            ord_=1,
            wbs="C7A.01.01",
            kind="task",
            title="Create packages topology + qyrox compatibility shim layer",
            why="Prime warns against big-bang rename and topology breakage.",
            do_text="Add packages/core, packages/providers/*, packages/template; keep old module paths re-exporting stable symbols.",
            deliverable="Dual-path import compatibility during migration.",
            done_text="Existing tests and scripts keep functioning while new package path lands.",
            target_path="packages",
            target_symbol="core/providers/template + shim modules",
            target_lines="new",
            anti_pattern="No flag-day rename.",
            phase="build",
        ),
        task(
            task_id="c7a_03",
            cycle_id="c7a",
            parent_id="c7a_01",
            ord_=2,
            wbs="C7A.01.02",
            kind="task",
            title="Add uv workspace + hatchling build-system metadata",
            why="C7 hard-constraint mandates uv + hatchling packaging path.",
            do_text="Set root workspace members and package-level build-system blocks; keep lockfile reproducibility.",
            deliverable="Workspace metadata supports multi-dist builds.",
            done_text="uv sync --frozen and python -m build both succeed.",
            target_path="pyproject.toml + packages/*/pyproject.toml",
            target_symbol="[tool.uv.workspace]|[build-system]",
            target_lines="root:1-54 (+new package files)",
            anti_pattern="No poetry/pipenv/cookiecutter detours.",
            phase="build",
        ),
        task(
            task_id="c7a_04",
            cycle_id="c7a",
            parent_id="c7a_01",
            ord_=3,
            wbs="C7A.01.03",
            kind="task",
            title="Define core project metadata, extras, and console script",
            why="Tiny core requires optional deps split and single CLI binary.",
            do_text="Move heavy deps to optional-dependencies; add project.scripts agentkit entry.",
            deliverable="core pyproject with extras: mcp/dbos/ui/monty/ptc/dev.",
            done_text="pip install core[...] behaves as expected.",
            target_path="packages/core/pyproject.toml",
            target_symbol="[project]|[project.optional-dependencies]|[project.scripts]",
            target_lines="new",
            anti_pattern="No always-on heavy deps in core base install.",
            phase="build",
        ),
        task(
            task_id="c7a_05",
            cycle_id="c7a",
            parent_id="c7a_01",
            ord_=4,
            wbs="C7A.01.04",
            kind="task",
            title="Define stable vs experimental API module boundaries",
            why="Spec requires freeze policy: contracts/spi stable only.",
            do_text="Publish stable modules under agentkit.contracts and agentkit.spi; move unstable to agentkit.experimental.*.",
            deliverable="Curated __all__ exports and import docs.",
            done_text="No deep-import examples in docs/tests.",
            target_path="packages/core/agentkit",
            target_symbol="contracts|spi|experimental namespaces",
            target_lines="new",
            anti_pattern="No accidental public API sprawl.",
            phase="build",
        ),
        task(
            task_id="c7a_06",
            cycle_id="c7a",
            parent_id="c7a_01",
            ord_=5,
            wbs="C7A.01.05",
            kind="task",
            title="Migrate import-layer and smoke tests to new package topology",
            why="Existing tests pin old contracts/runtime/infra/api layout.",
            do_text="Extend gates to cover packages/core/providers while preserving DAG assertions.",
            deliverable="Updated import/smoke tests for split topology.",
            done_text="Layer rules still fail-fast on architecture violations.",
            target_path="tests/unit/test_import_layers.py|tests/unit/test_smoke_imports.py",
            target_symbol="_LAYERS|smoke imports",
            target_lines="import_layers:18-67;smoke:4-38",
            anti_pattern="No disabled gates during migration.",
            phase="build",
        ),
        task(
            task_id="c7a_07",
            cycle_id="c7a",
            parent_id="c7a_01",
            ord_=6,
            wbs="C7A.01.06",
            kind="task",
            title="Add build/install matrix checks (core-only and extras)",
            why="Packaging regressions often hide until install time.",
            do_text="Add scripted checks for wheel/sdist build and pip install core + extras combos.",
            deliverable="Automated package matrix verification.",
            done_text="Install/import checks reproducibly pass on clean env.",
            target_path="Makefile|.github/workflows",
            target_symbol="build/install targets",
            target_lines="Makefile:1-27 (+new targets)",
            anti_pattern="No manual release-time only package validation.",
            phase="build",
        ),
        task(
            task_id="c7a_08",
            cycle_id="c7a",
            parent_id="c7a_01",
            ord_=7,
            wbs="C7A.01.07",
            kind="gate",
            title="Gate: core-alone import clean, extras optional",
            why="This is the crux of tiny-core doctrine.",
            do_text="Assert core imports without optional deps; assert extras pull only requested providers.",
            deliverable="Core dependency hygiene proof.",
            done_text="C7A ready for plugin discovery layer.",
            target_path="packages/core",
            target_symbol="core import smoke + extras checks",
            target_lines="new",
            anti_pattern="No hidden optional import at module import time.",
            phase="verify",
        ),
        # C7B
        task(
            task_id="c7b_01",
            cycle_id="c7b",
            parent_id=None,
            ord_=1,
            wbs="C7B.01",
            kind="epic",
            title="Ship plugin SPI and optional provider wrappers",
            why="Extensibility promise depends on strict SPI + entry-point loading.",
            do_text="Define small SPI, load plugins by entry-point groups, wrap existing adapters.",
            deliverable="Composable plugin runtime with fail-fast discovery.",
            done_text="Providers/executors/stores/models discoverable by id.",
            target_path="packages/core/agentkit",
            target_symbol="spi.py|plugins.py",
            target_lines="new",
            anti_pattern="No service-registry process or runtime monkeypatching.",
            phase="plan",
        ),
        task(
            task_id="c7b_02",
            cycle_id="c7b",
            parent_id="c7b_01",
            ord_=1,
            wbs="C7B.01.01",
            kind="task",
            title="Define SPI protocols (ToolProvider, Executor, Store, ModelProvider)",
            why="Tacit rule: keep SPI ruthless and minimal.",
            do_text="Create 4 protocol interfaces only; map existing runtime ports to adapters.",
            deliverable="agentkit.spi module with versioned interfaces.",
            done_text="SPI remains narrow and testable.",
            target_path="packages/core/agentkit/spi.py",
            target_symbol="ToolProvider|Executor|Store|ModelProvider",
            target_lines="new",
            anti_pattern="No protocol explosion.",
            phase="build",
        ),
        task(
            task_id="c7b_03",
            cycle_id="c7b",
            parent_id="c7b_01",
            ord_=2,
            wbs="C7B.01.02",
            kind="task",
            title="Implement entry-point loader with duplicate-id hard error",
            why="Plugin discovery must be deterministic and fail-fast.",
            do_text="Load group via importlib.metadata.entry_points(); crash on duplicate names; actionable missing plugin errors.",
            deliverable="agentkit.plugins loader utility.",
            done_text="plugins list and resolver path stable.",
            target_path="packages/core/agentkit/plugins.py",
            target_symbol="load(group)",
            target_lines="new",
            anti_pattern="No silent plugin shadowing.",
            phase="build",
        ),
        task(
            task_id="c7b_04",
            cycle_id="c7b",
            parent_id="c7b_01",
            ord_=3,
            wbs="C7B.01.03",
            kind="task",
            title="Create provider wrapper packages reusing existing adapters",
            why="Aggressive reuse directive forbids rewriting proven adapters.",
            do_text="Wrap infra/dbos, infra/mcp, monty, ptc, model gateway into optional provider dists with entry points.",
            deliverable="providers packages with thin adapter classes.",
            done_text="Runtime behavior preserved while packaging modularized.",
            target_path="packages/providers/*",
            target_symbol="dbos|mcp|monty|ptc|model wrappers",
            target_lines="new",
            anti_pattern="No logic fork between old/new adapter paths.",
            phase="build",
        ),
        task(
            task_id="c7b_05",
            cycle_id="c7b",
            parent_id="c7b_01",
            ord_=4,
            wbs="C7B.01.04",
            kind="task",
            title="Extend CLI: agentkit run/dev ui/plugins list",
            why="Spec requires one composable binary surface.",
            do_text="Implement Typer command set; delegate to existing runtime/HTTP flows where possible.",
            deliverable="agentkit CLI commands for init/run/dev/plugins.",
            done_text="Operators can discover and select plugins from CLI.",
            target_path="packages/core/agentkit/cli.py",
            target_symbol="Typer app commands",
            target_lines="new",
            anti_pattern="No second CLI path with divergent behavior.",
            phase="build",
        ),
        task(
            task_id="c7b_06",
            cycle_id="c7b",
            parent_id="c7b_01",
            ord_=5,
            wbs="C7B.01.05",
            kind="task",
            title="Add plugin seam tests: discovery, duplicates, missing extras",
            why="Plugin bugs should fail at seam tests before runtime.",
            do_text="Test entry-point enumeration, duplicate detection, and missing-extra error quality.",
            deliverable="Plugin seam test suite.",
            done_text="Discovery regressions caught pre-release.",
            target_path="tests",
            target_symbol="new plugin seam tests",
            target_lines="new",
            anti_pattern="No discovery behavior left untested.",
            phase="build",
        ),
        task(
            task_id="c7b_07",
            cycle_id="c7b",
            parent_id="c7b_01",
            ord_=6,
            wbs="C7B.01.06",
            kind="task",
            title="Implement optional import guards for extras-only symbols",
            why="Core import cleanliness relies on strict lazy optional imports.",
            do_text="Use explicit optional-import helper for provider paths and CLI subcommands that need extras.",
            deliverable="Consistent optional dependency guard pattern.",
            done_text="Missing extras raise actionable runtime error, not ImportError tracebacks.",
            target_path="packages/core/agentkit",
            target_symbol="optional import helper usage",
            target_lines="new",
            anti_pattern="No module-import-time hard dependency on extras.",
            phase="build",
        ),
        task(
            task_id="c7b_08",
            cycle_id="c7b",
            parent_id="c7b_01",
            ord_=7,
            wbs="C7B.01.07",
            kind="gate",
            title="Gate: entry-point discovery and extras matrix stable",
            why="C7B exit requires deterministic plugin behavior.",
            do_text="Run discovery tests + install matrix + CLI plugins list checks across enabled/disabled extras.",
            deliverable="Plugin ecosystem stability proof.",
            done_text="C7B ready for template productization.",
            target_path="packages/providers|tests",
            target_symbol="entry points + seam tests",
            target_lines="new",
            anti_pattern="No implicit dependency on dev environment state.",
            phase="verify",
        ),
        # C7C
        task(
            task_id="c7c_01",
            cycle_id="c7c",
            parent_id=None,
            ord_=1,
            wbs="C7C.01",
            kind="epic",
            title="Productize template and freeze API/upgrade policy",
            why="Spec requires copier path and long-term extension discipline.",
            do_text="Create update-safe template, regen tests, and public API boundaries.",
            deliverable="Copier template with reproducible golden path.",
            done_text="Template copy/update and release checks are automated.",
            target_path="packages/template",
            target_symbol="copier.yml + template tree",
            target_lines="new",
            anti_pattern="No throwaway scaffold with no update path.",
            phase="plan",
        ),
        task(
            task_id="c7c_02",
            cycle_id="c7c",
            parent_id="c7c_01",
            ord_=1,
            wbs="C7C.01.01",
            kind="task",
            title="Author copier template with one golden path",
            why="Template stack is currently absent.",
            do_text="Create copier.yml questions/tasks; scaffold backend+ui+plugin defaults with minimal knobs.",
            deliverable="Template capable of generating runnable project.",
            done_text="copier copy produces installable, testable output.",
            target_path="packages/template/copier.yml",
            target_symbol="template config + skeleton files",
            target_lines="new",
            anti_pattern="No over-parameterized template explosion.",
            phase="build",
        ),
        task(
            task_id="c7c_03",
            cycle_id="c7c",
            parent_id="c7c_01",
            ord_=2,
            wbs="C7C.01.02",
            kind="task",
            title="Embed reused bootstrap/lint/test flows into template output",
            why="Reuse existing proven scripts and gates aggressively.",
            do_text="Transplant bootstrap, integration, lint-tools, gen:api, and CI scripts into template defaults.",
            deliverable="Template output includes full dev/CI flow.",
            done_text="Generated project boots and runs tests out-of-box.",
            target_path="packages/template",
            target_symbol="tasks/scripts/workflows in scaffold",
            target_lines="new",
            anti_pattern="No bespoke scripts diverging from repo doctrine.",
            phase="build",
        ),
        task(
            task_id="c7c_04",
            cycle_id="c7c",
            parent_id="c7c_01",
            ord_=3,
            wbs="C7C.01.03",
            kind="task",
            title="Add template regen/update test harness",
            why="Template drift must be detected continuously.",
            do_text="Create CI job: copier copy -> sync -> ui tests; then copier update on fixture project.",
            deliverable="Automated copy+update regression tests.",
            done_text="Template changes cannot silently break downstream consumers.",
            target_path="scripts|.github/workflows",
            target_symbol="template regen test commands",
            target_lines="new",
            anti_pattern="No untested template evolution.",
            phase="build",
        ),
        task(
            task_id="c7c_05",
            cycle_id="c7c",
            parent_id="c7c_01",
            ord_=4,
            wbs="C7C.01.04",
            kind="task",
            title="Document API freeze/extension policy and no-deep-import rule",
            why="Public API stability must be explicit and enforceable.",
            do_text="Mark stable modules, experimental namespace, SPI versioning, and extension policy in docs/README.",
            deliverable="Clear API lifecycle policy docs.",
            done_text="Plugin authors have stable contract and upgrade guidance.",
            target_path="README.md|docs/procedures.md",
            target_symbol="public API policy sections",
            target_lines="README:56-92;procedures:3-27",
            anti_pattern="No undocumented breaking changes.",
            phase="build",
        ),
        task(
            task_id="c7c_06",
            cycle_id="c7c",
            parent_id="c7c_01",
            ord_=5,
            wbs="C7C.01.05",
            kind="task",
            title="Add release pipeline checks for build/install/template smoke",
            why="C7 sign-off requires packaging + template reproducibility evidence.",
            do_text="Automate uv sync --frozen, python -m build, extras install, copier copy/update smoke.",
            deliverable="Release check script/workflow.",
            done_text="Every release candidate is validated across package+template surfaces.",
            target_path="Makefile|.github/workflows",
            target_symbol="release targets/jobs",
            target_lines="new",
            anti_pattern="No release by manual checklist memory.",
            phase="build",
        ),
        task(
            task_id="c7c_07",
            cycle_id="c7c",
            parent_id="c7c_01",
            ord_=6,
            wbs="C7C.01.06",
            kind="gate",
            title="Gate: satisfy full C7 verification checklist",
            why="Spec requires deterministic proof for packaging/plugin/template objectives.",
            do_text="Execute all C7 verify checks and archive outputs/logs for handoff.",
            deliverable="C7 sign-off evidence matrix.",
            done_text="Spec-0/04 fully shipped.",
            target_path="spec-0/04-spec.md",
            target_symbol="C7 VERIFICATION CHECKLIST",
            target_lines="462-471",
            anti_pattern="No unproven claims of template/plugin readiness.",
            phase="harden",
        ),
    ]
    db.executemany(
        """
        INSERT INTO task(
            id,cycle_id,parent_id,ord,wbs,kind,title,why,do_text,deliverable,done_text,
            target_path,target_symbol,target_lines,anti_pattern,phase
        ) VALUES (
            :id,:cycle_id,:parent_id,:ord,:wbs,:kind,:title,:why,:do_text,:deliverable,:done_text,
            :target_path,:target_symbol,:target_lines,:anti_pattern,:phase
        )
        """,
        tasks,
    )

    dep_rows: list[tuple[str, str, str, str, str]] = []
    dep_ord = 1

    def add_dep(before: str, after: str, kind: str, why: str) -> None:
        nonlocal dep_ord
        dep_rows.append((f"d{dep_ord:03d}", before, after, kind, why))
        dep_ord += 1

    for root, first in [
        ("c6a_01", "c6a_02"),
        ("c6b_01", "c6b_02"),
        ("c6c_01", "c6c_02"),
        ("c6d_01", "c6d_02"),
        ("c7a_01", "c7a_02"),
        ("c7b_01", "c7b_02"),
        ("c7c_01", "c7c_02"),
    ]:
        add_dep(root, first, "enables", "Epic authorizes execution subtree.")

    for seq in [
        [
            "c6a_02",
            "c6a_03",
            "c6a_04",
            "c6a_05",
            "c6a_06",
            "c6a_07",
            "c6a_08",
            "c6a_09",
            "c6a_10",
            "c6a_11",
        ],
        ["c6b_02", "c6b_03", "c6b_04", "c6b_05", "c6b_06", "c6b_07", "c6b_08", "c6b_09"],
        ["c6c_02", "c6c_03", "c6c_04", "c6c_05", "c6c_06", "c6c_07", "c6c_08", "c6c_09"],
        ["c6d_02", "c6d_03", "c6d_04", "c6d_05", "c6d_06", "c6d_07", "c6d_08"],
        ["c7a_02", "c7a_03", "c7a_04", "c7a_05", "c7a_06", "c7a_07", "c7a_08"],
        ["c7b_02", "c7b_03", "c7b_04", "c7b_05", "c7b_06", "c7b_07", "c7b_08"],
        ["c7c_02", "c7c_03", "c7c_04", "c7c_05", "c7c_06", "c7c_07"],
    ]:
        for before, after in pairwise(seq):
            add_dep(before, after, "blocks", "Ordered implementation sequence.")

    for before, after, why in [
        ("c6a_11", "c6b_01", "UI build starts only after backend contracts/routes stabilize."),
        ("c6b_09", "c6c_01", "UX work starts on stable typed scaffold."),
        ("c6c_09", "c6d_01", "Operational hardening follows feature-complete UX."),
        ("c6d_08", "c7a_01", "Packaging split begins after C6 ship gate."),
        ("c7a_08", "c7b_01", "Plugin work depends on stable core packaging."),
        ("c7b_08", "c7c_01", "Template productization depends on stable plugins."),
    ]:
        add_dep(before, after, "blocks", why)

    db.executemany(
        "INSERT INTO task_dep(id,before_task_id,after_task_id,kind,why) VALUES (?,?,?,?,?)",
        dep_rows,
    )

    # Default source grounding per cycle.
    cycle_default_sources: dict[str, list[tuple[str, str]]] = {
        "c6a": [
            ("sp04_c6_task", "mandate"),
            ("sp04_hard", "guardrail"),
            ("learn_all", "guardrail"),
        ],
        "c6b": [
            ("sp04_c6_task", "mandate"),
            ("sp04_c6_tacit", "guardrail"),
            ("learn_all", "guardrail"),
        ],
        "c6c": [
            ("sp04_c6_task", "mandate"),
            ("sp04_c6_tacit", "guardrail"),
            ("learn_all", "guardrail"),
        ],
        "c6d": [
            ("sp04_c6_verify", "mandate"),
            ("sp04_c6_task", "guardrail"),
            ("learn_all", "guardrail"),
        ],
        "c7a": [
            ("sp04_c7_task", "mandate"),
            ("sp04_hard", "guardrail"),
            ("learn_all", "guardrail"),
        ],
        "c7b": [
            ("sp04_c7_task", "mandate"),
            ("sp04_c7_tacit", "guardrail"),
            ("learn_all", "guardrail"),
        ],
        "c7c": [
            ("sp04_c7_verify", "mandate"),
            ("sp04_c7_task", "guardrail"),
            ("learn_all", "guardrail"),
        ],
    }

    specific_sources: dict[str, list[tuple[str, str]]] = {
        "c6a_02": [("c_api", "rationale"), ("c_codec", "guardrail"), ("test_codec_gate", "verify")],
        "c6a_03": [
            ("repo_run", "rationale"),
            ("db_models", "rationale"),
            ("sp04_c6_verify", "verify"),
        ],
        "c6a_04": [
            ("repo_step", "rationale"),
            ("rt_list_steps", "rationale"),
            ("c_step", "rationale"),
        ],
        "c6a_05": [("ports_store", "guardrail"), ("test_import_layers", "verify")],
        "c6a_06": [("api_runs", "rationale"), ("openapi_paths", "verify")],
        "c6a_07": [("api_steps", "rationale"), ("rt_list_steps", "rationale")],
        "c6a_08": [
            ("api_runs_admin", "rationale"),
            ("rt_trace", "rationale"),
            ("test_admin_api", "verify"),
        ],
        "c6a_09": [
            ("api_events", "rationale"),
            ("rt_stream", "rationale"),
            ("test_sse_api", "verify"),
        ],
        "c6a_10": [
            ("openapi_test", "verify"),
            ("test_runs_api", "verify"),
            ("test_sse_api", "verify"),
        ],
        "c6a_11": [
            ("rules_arch", "guardrail"),
            ("rules_contract", "guardrail"),
            ("rules_exec", "guardrail"),
            ("test_import_layers", "verify"),
            ("test_codec_gate", "verify"),
        ],
        "c6b_02": [
            ("repo_root", "rationale"),
            ("gitignore_root", "guardrail"),
            ("sp04_c6_snip", "rationale"),
        ],
        "c6b_05": [("openapi_test", "guardrail"), ("openapi_paths", "rationale")],
        "c6b_08": [
            ("mk_ci", "rationale"),
            ("gitignore_root", "rationale"),
            ("repo_root", "rationale"),
        ],
        "c6b_09": [("sp04_c6_verify", "verify"), ("openapi_test", "verify")],
        "c6c_04": [
            ("c_events", "rationale"),
            ("dbos_steps_core", "rationale"),
            ("dbos_steps_model", "rationale"),
        ],
        "c6c_07": [
            ("api_runs_admin", "rationale"),
            ("test_admin_api", "verify"),
            ("runtime_cli", "rationale"),
        ],
        "c6c_08": [
            ("repo_artifact", "rationale"),
            ("c_model_call", "rationale"),
            ("c_tool_call", "rationale"),
            ("c_mcp_call", "rationale"),
        ],
        "c6c_09": [("sp04_c6_verify", "verify")],
        "c6d_02": [
            ("api_events", "rationale"),
            ("rt_stream", "rationale"),
            ("test_sse_api", "verify"),
        ],
        "c6d_07": [("mk_ci", "rationale"), ("repo_root", "rationale")],
        "c6d_08": [
            ("sp04_c6_verify", "verify"),
            ("test_perf_tool", "verify"),
            ("test_perf_event", "verify"),
            ("test_resume", "verify"),
        ],
        "c7a_02": [("readme_arch", "rationale"), ("test_smoke_imports", "verify")],
        "c7a_03": [("pyproj_core", "rationale"), ("sp04_c7_snip", "rationale")],
        "c7a_04": [("pyproj_core", "rationale"), ("sp04_c7_snip", "rationale")],
        "c7a_05": [("sp04_c7_tacit", "rationale"), ("readme_arch", "rationale")],
        "c7a_06": [
            ("test_import_layers", "verify"),
            ("test_smoke_imports", "verify"),
            ("rules_arch", "guardrail"),
        ],
        "c7a_07": [("sp04_c7_verify", "verify"), ("mk_ci", "rationale")],
        "c7a_08": [("sp04_c7_verify", "verify"), ("test_smoke_imports", "verify")],
        "c7b_02": [
            ("ports_tools", "rationale"),
            ("ports_executor", "rationale"),
            ("ports_store", "rationale"),
            ("ports_model", "rationale"),
        ],
        "c7b_03": [("sp04_c7_snip", "rationale"), ("repo_root", "rationale")],
        "c7b_04": [
            ("ports_durable", "rationale"),
            ("ports_router", "rationale"),
            ("ports_rlm", "rationale"),
            ("mcp_adapters", "rationale"),
            ("dbos_runtime", "rationale"),
        ],
        "c7b_05": [("runtime_cli", "rationale"), ("sp04_c7_task", "mandate")],
        "c7b_06": [("test_smoke_imports", "verify"), ("mk_ci", "rationale")],
        "c7b_07": [("sp04_c7_tacit", "guardrail"), ("pyproj_core", "rationale")],
        "c7b_08": [("sp04_c7_verify", "verify")],
        "c7c_02": [("sp04_c7_snip", "rationale"), ("repo_root", "rationale")],
        "c7c_03": [
            ("bootstrap_doc", "rationale"),
            ("mk_ci", "rationale"),
            ("script_integration", "rationale"),
        ],
        "c7c_04": [("sp04_c7_snip", "rationale"), ("mk_ci", "rationale")],
        "c7c_05": [("sp04_c7_tacit", "guardrail"), ("readme_arch", "rationale")],
        "c7c_06": [("sp04_c7_verify", "verify"), ("pyproj_core", "rationale")],
        "c7c_07": [
            ("sp04_c7_verify", "verify"),
            ("rules_arch", "guardrail"),
            ("rules_contract", "guardrail"),
            ("rules_exec", "guardrail"),
        ],
    }

    source_ids = {r["id"] for r in db.execute("SELECT id FROM source_span").fetchall()}
    task_sources: set[tuple[str, str, str]] = set()
    task_ids = [t["id"] for t in tasks]
    for tid in task_ids:
        cycle_key = tid.split("_")[0]
        for sid, role in cycle_default_sources[cycle_key]:
            if sid in source_ids:
                task_sources.add((tid, sid, role))
        for sid, role in specific_sources.get(tid, []):
            if sid in source_ids:
                task_sources.add((tid, sid, role))

    db.executemany(
        "INSERT INTO task_source(task_id,source_span_id,role) VALUES (?,?,?)",
        sorted(task_sources),
    )

    db.executemany(
        """
        INSERT INTO snippet(id,ord,track,title,instruction,lang,body,source_span_id)
        VALUES (:id,:ord,:track,:title,:instruction,:lang,:body,:source_span_id)
        """,
        snippets,
    )

    snippet_id_set = {s["id"] for s in snippets}
    task_snippet_map: dict[str, list[str]] = {
        "c6a_02": ["b01"],
        "c6a_03": ["b02"],
        "c6a_07": ["b03"],
        "c6a_08": ["b04"],
        "c6a_09": ["b05"],
        "c6a_10": ["b06"],
        "c6b_02": ["s01", "s02", "s03", "s04"],
        "c6b_03": ["s05"],
        "c6b_04": ["s06", "s07"],
        "c6b_05": ["s09", "s10", "s11"],
        "c6b_06": ["s08"],
        "c6b_07": ["s17", "s18"],
        "c6c_02": ["s12", "s13", "s21", "s22", "s23"],
        "c6c_03": ["s14", "s16"],
        "c6c_05": ["s19", "s19b"],
        "c6c_06": ["s20"],
        "c6d_02": ["s15"],
        "c6d_03": ["s24", "s24b"],
        "c6d_05": ["s25"],
        "c7a_03": ["p01", "p03", "p04", "p16"],
        "c7a_04": ["p02", "p05", "p06"],
        "c7a_07": ["p17"],
        "c7b_02": ["p09"],
        "c7b_03": ["p07", "p08"],
        "c7b_05": ["p18"],
        "c7b_07": ["p10"],
        "c7c_02": ["p11", "p12", "p13"],
        "c7c_04": ["p14"],
        "c7c_06": ["p15", "p17"],
    }
    task_snippet_rows: list[tuple[str, str, str]] = []
    for task_id, sids in task_snippet_map.items():
        for sid in sids:
            if sid in snippet_id_set:
                task_snippet_rows.append((task_id, sid, "seed"))

    db.executemany(
        "INSERT INTO task_snippet(task_id,snippet_id,role) VALUES (?,?,?)",
        sorted(set(task_snippet_rows)),
    )

    cycle_gates = [
        (
            "g_c6a_01",
            "c6a",
            1,
            "OpenAPI delta intentional",
            "Snapshot diff contains only list/detail/trace-content + SSE alias additions.",
        ),
        (
            "g_c6a_02",
            "c6a",
            2,
            "Kernel regression pass",
            "import-layer + codec seam + phase3 fail-closed tests remain green.",
        ),
        (
            "g_c6b_01",
            "c6b",
            1,
            "UI scaffold deterministic",
            "pnpm dev boots /runs shell; pnpm gen:api rerun yields no diff.",
        ),
        (
            "g_c6c_01",
            "c6c",
            1,
            "Deep-link correctness",
            "tab+step+inspector mode restore from URL alone.",
        ),
        (
            "g_c6c_02",
            "c6c",
            2,
            "State coverage",
            "empty/1/10k list+detail views are usable with virtualization.",
        ),
        ("g_c6d_01", "c6d", 1, "C6 verify: boot", "pnpm dev loads /runs <2s with clean console."),
        ("g_c6d_02", "c6d", 2, "C6 verify: codegen", "pnpm gen:api deterministic."),
        ("g_c6d_03", "c6d", 3, "C6 verify: states", "empty/1/10k scenarios pass."),
        (
            "g_c6d_04",
            "c6d",
            4,
            "C6 verify: SSE resume",
            "mid-stream reconnect continues without dup events.",
        ),
        ("g_c6d_05", "c6d", 5, "C6 verify: diff", "same run diff empty; changed keys highlighted."),
        ("g_c6d_06", "c6d", 6, "C6 verify: MSW", "MSW renders /runs without backend."),
        ("g_c6d_07", "c6d", 7, "C6 verify: lighthouse", "No egregious layout shift."),
        (
            "g_c7a_01",
            "c7a",
            1,
            "C7 verify: frozen sync",
            "uv sync --frozen works from clean checkout.",
        ),
        (
            "g_c7a_02",
            "c7a",
            2,
            "C7 verify: build/install",
            "python -m build + install core and extras succeeds.",
        ),
        (
            "g_c7b_01",
            "c7b",
            1,
            "C7 verify: plugins",
            "entry-point list works; duplicates hard-error; missing provider actionable.",
        ),
        ("g_c7c_01", "c7c", 1, "C7 verify: copier copy", "copier copy outputs runnable project."),
        (
            "g_c7c_02",
            "c7c",
            2,
            "C7 verify: copier update",
            "copier update applies template drift safely.",
        ),
        (
            "g_c7c_03",
            "c7c",
            3,
            "C7 verify: UI mock boot",
            "template UI runs with MSW mock backend.",
        ),
    ]
    db.executemany(
        "INSERT INTO cycle_gate(id,cycle_id,ord,title,check_text) VALUES (?,?,?,?,?)",
        cycle_gates,
    )

    meta_rows = [
        ("scope", "Ship spec-0/04-spec.md C6+C7 via multi-cycle HTN."),
        ("style", "Ultra-terse, expert-facing, opinionated, reuse-first."),
        ("date_context", "Plan anchored to February 2026 constraints and repository state."),
        ("spec_path", str(SPEC.relative_to(ROOT))),
        ("prime_path", str(PRIME.relative_to(ROOT))),
        ("learn_path", "spec-0/00-learnings.sqlite"),
        ("prime_generated_at", prime_meta.get("generated_at", "unknown")),
        (
            "query_outline",
            "SELECT printf('%s%s', substr('                    ',1,depth*2), wbs||' '||title) FROM task_outline;",
        ),
        (
            "query_build_queue",
            "SELECT id,wbs,title,target_path FROM task WHERE phase='build' ORDER BY cycle_id, parent_id, ord;",
        ),
        (
            "query_blockers",
            "SELECT d.before_task_id,d.after_task_id,d.kind,d.why FROM task_dep d WHERE d.kind='blocks' ORDER BY d.id;",
        ),
    ]
    db.executemany("INSERT INTO meta(key,value) VALUES (?,?)", meta_rows)

    missing_grounding = db.execute(
        """
        SELECT t.id
        FROM task t
        WHERE NOT EXISTS (SELECT 1 FROM task_source ts WHERE ts.task_id=t.id)
          AND NOT EXISTS (SELECT 1 FROM task_snippet sn WHERE sn.task_id=t.id)
        """
    ).fetchall()
    if missing_grounding:
        raise RuntimeError(f"ungrounded tasks: {[r['id'] for r in missing_grounding]}")

    db.commit()
    db.close()

    print(f"wrote {OUT}")
    print(f"cycles={len(cycles)} tasks={len(tasks)} deps={len(dep_rows)} snippets={len(snippets)}")


if __name__ == "__main__":
    main()
