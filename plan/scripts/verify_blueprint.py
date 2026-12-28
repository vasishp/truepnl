#!/usr/bin/env python3
"""Deterministic verification lever for TrueP&L MVP implementation blueprint.

Validates:
1. Task DAG completeness, topological wave ordering, and cycle freedom.
2. 100% GLOBAL pairwise disjoint `owned_paths` across all 9 tasks (preventing both
   same-wave race collisions and cross-wave file mutations such as `tsconfig.json`),
   plus explicit ownership of `.gitignore`, `next-env.d.ts`, `tailwind.config.ts`,
   and `apps/web/playwright.config.ts`.
3. On-disk existence of every skill in `assigned_skills`, mechanical `verification_command`
   presence (zero `pnpm`/`yarn` drift), worker prompts (including zero em/en dashes inside
   fenced prompt prose), and Captain `[BLOCKER-*]` rubric.
4. Exhaustive UX `stateDiagram-v2` coverage (`loading`, `empty`, `populated`,
   `stale_or_embargoed`, `disputed_or_partial`, `error`) across all 5 UX flows in
   `IMPLEMENTATION_SPEC.md`, plus complete Section 2.3 TypeScript schema definitions,
   competing `architect` shapes, and formal invariants.
5. Negative mutation self-checks proving overlap, prompt-dash, and statechart detectors
   provably fail on broken input.
6. Zero `unslop` lint issues across `plan/` and `research/`.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path("/Users/vasishp/Desktop/Buildathon")
SPEC_PATH = ROOT / "plan" / "IMPLEMENTATION_SPEC.md"
DAG_PATH = ROOT / "plan" / "TASK_DAG.md"
SKILLS_DIR = ROOT / ".agents" / "skills"
UNSLOP_SCRIPT = SKILLS_DIR / "unslop" / "scripts" / "check_unslop.py"

REQUIRED_UI_STATES = (
    "loading",
    "empty",
    "populated",
    "stale_or_embargoed",
    "disputed_or_partial",
    "error",
)

EXPECTED_TASKS = (
    "W0-CONTRACTS",
    "W1-QUANT",
    "W1-PARSER",
    "W1-TELEGRAM",
    "W1-UI-COMPONENTS",
    "W1-INFRA",
    "W2-API-BFF",
    "W2-WEB-APP",
    "W3-VERIFY",
)

REQUIRED_EXPLICIT_OWNED_FILES = (
    ".gitignore",
    "pyproject.toml",
    "apps/web/package.json",
    "apps/web/tsconfig.json",
    "apps/web/next-env.d.ts",
    "apps/web/tailwind.config.ts",
    "apps/web/vitest.config.ts",
    "apps/web/next.config.mjs",
    "apps/web/playwright.config.ts",
)

REQUIRED_TS_SCHEMAS = (
    "export interface StatutoryCostBreakdown",
    "export interface RupeeSimulator100k",
    "export interface ThreeLineSeriesPoint",
    "export interface ForensicScorecard5Badges",
    "export interface UnparsedMediaTelemetry",
    "export interface ChannelSummaryCard",
    "export type AuditedTradeRow",
    "export type ChannelAuditApiResponse",
    "export interface ArchivedEventProofItem",
    "export interface TradeTamperAndCostProof",
    "export interface BotForwardCheckRequest",
    "export type BotQuickCheckResponse",
    "export interface SanitizedChannelOption",
    "export type QrSessionStatusResponse",
)


@dataclass(frozen=True)
class TaskSpec:
    task_id: str
    wave: int
    role: str
    depends_on: tuple[str, ...]
    assigned_skills: tuple[str, ...]
    owned_paths: tuple[str, ...]
    read_only_inputs: tuple[str, ...]
    verification_command: str


def _parse_yaml_block(block: str) -> TaskSpec:
    scalars: dict[str, str] = {}
    lists: dict[str, list[str]] = {}
    current_list_key: str | None = None

    for raw_line in block.splitlines():
        line = raw_line.rstrip()
        if not line or line.lstrip().startswith("#"):
            continue
        if line.startswith("  - "):
            if current_list_key is None:
                raise ValueError(f"Orphan list item in YAML block: {line}")
            val = line[4:].strip().strip('"').strip("'")
            lists[current_list_key].append(val)
            continue

        current_list_key = None
        if ":" not in line:
            raise ValueError(f"Malformed YAML line: {line}")
        key, rest = line.split(":", 1)
        key = key.strip()
        rest = rest.strip()
        if rest == "[]":
            lists[key] = []
        elif rest == "":
            lists[key] = []
            current_list_key = key
        else:
            scalars[key] = rest.strip('"').strip("'")

    return TaskSpec(
        task_id=scalars["task_id"],
        wave=int(scalars["wave"]),
        role=scalars["role"],
        depends_on=tuple(lists.get("depends_on", [])),
        assigned_skills=tuple(lists["assigned_skills"]),
        owned_paths=tuple(lists["owned_paths"]),
        read_only_inputs=tuple(lists["read_only_inputs"]),
        verification_command=scalars["verification_command"],
    )


def extract_tasks_and_prompts(dag_markdown: str) -> tuple[list[TaskSpec], list[str]]:
    yaml_blocks = re.findall(r"```yaml\n(task_id:.*?)```", dag_markdown, flags=re.DOTALL)
    tasks = [_parse_yaml_block(b) for b in yaml_blocks]
    worker_blocks = re.findall(
        r"```markdown\n(You are \*\*Worker `([A-Z0-9\-]+)`.*?)\n```",
        dag_markdown,
        flags=re.DOTALL,
    )
    prompt_texts = [wb[0] for wb in worker_blocks]
    prompt_ids = tuple(wb[1] for wb in worker_blocks)
    task_ids = tuple(t.task_id for t in tasks)
    if prompt_ids != task_ids:
        raise ValueError(
            f"Worker prompt IDs {prompt_ids} do not match YAML task IDs {task_ids}"
        )

    all_md_prompts = re.findall(r"```markdown\n(.*?)\n```", dag_markdown, flags=re.DOTALL)
    for idx, block_text in enumerate(all_md_prompts, start=1):
        stripped = re.sub(r"`[^`]*`", "", block_text)
        if "—" in stripped or "–" in stripped:
            raise ValueError(
                f"Fenced markdown prompt block #{idx} in TASK_DAG.md contains em/en dash"
            )
    return tasks, prompt_texts


def paths_overlap(glob_a: str, glob_b: str) -> bool:
    """Return True if two repo path globs can match the same file."""
    a_is_dir = glob_a.endswith("/**") or glob_a.endswith("/")
    b_is_dir = glob_b.endswith("/**") or glob_b.endswith("/")
    norm_a = re.sub(r"/\*\*$", "", glob_a).rstrip("/")
    norm_b = re.sub(r"/\*\*$", "", glob_b).rstrip("/")

    if norm_a == norm_b:
        return True
    if a_is_dir and norm_b.startswith(norm_a + "/"):
        return True
    if b_is_dir and norm_a.startswith(norm_b + "/"):
        return True
    return False


def assert_global_disjoint_ownership(tasks: list[TaskSpec]) -> None:
    """Assert 100% global pairwise path disjointness across all waves + config coverage."""
    for i in range(len(tasks)):
        for j in range(i + 1, len(tasks)):
            t1, t2 = tasks[i], tasks[j]
            for p1 in t1.owned_paths:
                for p2 in t2.owned_paths:
                    if paths_overlap(p1, p2):
                        raise ValueError(
                            f"Path collision between {t1.task_id} (wave {t1.wave}: {p1}) "
                            f"and {t2.task_id} (wave {t2.wave}: {p2})"
                        )

    all_owned = {p for t in tasks for p in t.owned_paths}
    for req_file in REQUIRED_EXPLICIT_OWNED_FILES:
        if req_file not in all_owned:
            raise ValueError(f"Required build/config file '{req_file}' has no explicit owner")


def assert_valid_dag(tasks: list[TaskSpec]) -> list[str]:
    by_id = {t.task_id: t for t in tasks}
    if tuple(by_id.keys()) != EXPECTED_TASKS:
        raise ValueError(f"Expected tasks {EXPECTED_TASKS}, found {tuple(by_id.keys())}")

    in_degree = {t.task_id: 0 for t in tasks}
    adj: dict[str, list[str]] = {t.task_id: [] for t in tasks}

    for t in tasks:
        if t.wave > 0 and not t.depends_on:
            raise ValueError(f"Task {t.task_id} in wave {t.wave} has empty depends_on")
        for dep_id in t.depends_on:
            if dep_id not in by_id:
                raise ValueError(f"Task {t.task_id} depends on unknown task {dep_id}")
            dep_task = by_id[dep_id]
            if dep_task.wave >= t.wave:
                raise ValueError(
                    f"Wave ordering violation: {t.task_id} (wave {t.wave}) "
                    f"depends on {dep_id} (wave {dep_task.wave})"
                )
            adj[dep_id].append(t.task_id)
            in_degree[t.task_id] += 1

    queue = deque([tid for tid, deg in in_degree.items() if deg == 0])
    topo: list[str] = []
    while queue:
        curr = queue.popleft()
        topo.append(curr)
        for nxt in adj[curr]:
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                queue.append(nxt)

    if len(topo) != len(tasks):
        raise ValueError("Cycle detected in TASK_DAG.md")
    return topo


def assert_skills_and_commands(tasks: list[TaskSpec], dag_markdown: str) -> None:
    for t in tasks:
        if not t.assigned_skills:
            raise ValueError(f"{t.task_id} has empty assigned_skills")
        for skill in t.assigned_skills:
            skill_md = SKILLS_DIR / skill / "SKILL.md"
            if not skill_md.is_file():
                raise ValueError(f"{t.task_id} references missing skill: {skill_md}")
        if not t.verification_command:
            raise ValueError(f"{t.task_id} missing verification_command")
        if "pnpm" in t.verification_command or "yarn" in t.verification_command:
            raise ValueError(
                f"{t.task_id} uses uninstalled package manager in verification_command: "
                f"{t.verification_command}"
            )
        if not any(
            runner in t.verification_command
            for runner in (".venv/bin/pytest", "npm --prefix apps/web", "bash .agents/skills/verify-truepnl")
        ):
            raise ValueError(f"{t.task_id} verification_command lacks concrete test runner")

    for blocker_tag in (
        "[BLOCKER-ARCH]",
        "[BLOCKER-BUG]",
        "[BLOCKER-UX]",
        "[BLOCKER-TRUST]",
        "[NIT]",
        "IMPLEMENTATION_LEDGER.md",
    ):
        if blocker_tag not in dag_markdown:
            raise ValueError(f"TASK_DAG.md missing required Captain rubric element: {blocker_tag}")


def assert_ux_statecharts_and_spec(spec_markdown: str) -> int:
    flow_sections = re.split(r"(?=^### 3\.[2-6] Flow [1-5]:)", spec_markdown, flags=re.MULTILINE)
    matched_flows = [s for s in flow_sections if s.startswith("### 3.")]
    if len(matched_flows) != 5:
        raise ValueError(f"Expected 5 UX flow subsections in Section 3, found {len(matched_flows)}")

    for idx, flow_text in enumerate(matched_flows, start=1):
        diagrams = re.findall(r"```mermaid\n(stateDiagram-v2.*?)```", flow_text, flags=re.DOTALL)
        if len(diagrams) != 1:
            raise ValueError(f"Flow {idx} must have exactly 1 stateDiagram-v2 block, found {len(diagrams)}")
        diagram_body = diagrams[0]
        for state_name in REQUIRED_UI_STATES:
            if not re.search(rf"\b{re.escape(state_name)}\b", diagram_body):
                raise ValueError(
                    f"Flow {idx} stateDiagram-v2 omits required UI state '{state_name}'"
                )

    for ts_sig in REQUIRED_TS_SCHEMAS:
        if ts_sig not in spec_markdown:
            raise ValueError(f"IMPLEMENTATION_SPEC.md Section 2.3 missing TS schema '{ts_sig}'")

    required_anchors = (
        "DEC-01",
        "DEC-09",
        "Shape A",
        "Shape B",
        "STATUTORY_DISCLAIMER_TEXT",
        "BNS356_FORBIDDEN_PATTERNS",
        "TRUEPNL_LOCAL_REF_CLOCK_IST",
        "STOCK_OPTION_PHYSICAL_DELIVERY_TRAP",
        "BTST_GAP_THROUGH_SL",
        "AVERAGING_DOWN_NO_SL",
        "UNEXECUTABLE_MISSING_EXPIRY",
        "MISSING_STOP_LOSS",
        "STALE_OR_FAKE_EXPIRY_CLAIM",
        "DISQUALIFIED_FORWARDED_CALL",
        "Invariant 1",
        "Invariant 4",
        "/api/v1/bot/forward-check",
        "/api/v1/webhooks/telegram-bot",
        "/api/v1/telegram/qr-session",
    )
    for anchor in required_anchors:
        if anchor not in spec_markdown:
            raise ValueError(f"IMPLEMENTATION_SPEC.md missing required contract/invariant '{anchor}'")

    return len(matched_flows)


def run_negative_mutation_self_tests(
    tasks: list[TaskSpec], spec_markdown: str, dag_markdown: str
) -> None:
    """Verify detectors provably fail on mutated/broken inputs (`no-prose` rule)."""
    # 1. Colliding path mutation must fail
    colliding = [
        *tasks,
        TaskSpec(
            task_id="W1-COLLIDE",
            wave=1,
            role="Collision Probe",
            depends_on=("W0-CONTRACTS",),
            assigned_skills=("tdd",),
            owned_paths=("packages/quant_engine/truepnl_quant/sub/**",),
            read_only_inputs=(),
            verification_command=".venv/bin/pytest",
        ),
    ]
    try:
        assert_global_disjoint_ownership(colliding)
        raise AssertionError("Negative test failed: overlapping paths were not caught")
    except ValueError:
        pass

    # 2. Missing UI state (`stale_or_embargoed`) in Flow 2 must fail
    mutated_spec = spec_markdown.replace("stale_or_embargoed", "stale_removed", 2)
    try:
        assert_ux_statecharts_and_spec(mutated_spec)
        raise AssertionError("Negative test failed: missing UI state in statechart was not caught")
    except ValueError:
        pass

    # 3. Em dash injected into fenced worker prompt must fail
    mutated_dag = dag_markdown.replace("Deliverables", "Deliverables — broken", 1)
    try:
        extract_tasks_and_prompts(mutated_dag)
        raise AssertionError("Negative test failed: em dash inside worker prompt was not caught")
    except ValueError:
        pass


def run_unslop_check() -> None:
    proc = subprocess.run(
        [sys.executable, str(UNSLOP_SCRIPT), str(ROOT / "plan"), str(ROOT / "research")],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"check_unslop.py failed:\n{proc.stdout}\n{proc.stderr}")


def main() -> int:
    spec_md = SPEC_PATH.read_text(encoding="utf-8")
    dag_md = DAG_PATH.read_text(encoding="utf-8")

    tasks, prompts = extract_tasks_and_prompts(dag_md)
    topo_order = assert_valid_dag(tasks)
    assert_global_disjoint_ownership(tasks)
    assert_skills_and_commands(tasks, dag_md)
    flow_count = assert_ux_statecharts_and_spec(spec_md)
    run_negative_mutation_self_tests(tasks, spec_md, dag_md)
    run_unslop_check()

    print("=== TRUEP&L IMPLEMENTATION BLUEPRINT VERIFICATION PASSED (EXIT 0) ===")
    print(f"[PASS] DAG topology valid & cycle-free ({len(tasks)} tasks): {' -> '.join(topo_order)}")
    print(
        "[PASS] Global pairwise `owned_paths` verified 100% disjoint across all waves + "
        f"{len(REQUIRED_EXPLICIT_OWNED_FILES)} explicit config files covered"
    )
    print(
        f"[PASS] {len(prompts)}/{len(tasks)} dash-free worker prompts + all on-disk skills & commands verified"
    )
    print(
        f"[PASS] {flow_count}/5 UX flows + {len(REQUIRED_TS_SCHEMAS)} frozen TS contracts verified"
    )
    print("[PASS] 3/3 negative mutation self-checks failed as expected")
    print("[PASS] check_unslop.py passed across `plan/` and `research/` (0 issues)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
