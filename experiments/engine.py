import os
import sys
import csv
import time
import datetime
import subprocess
import logging
from pathlib import Path
from typing import Any

import litellm
litellm.set_verbose = True  # Enable verbose LiteLLM logging for real per-call latency tracking

repo_root = Path(__file__).parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

rate_limit_log_path = repo_root / "experiments" / "results" / "rate_limit_events.log"
rate_limit_log_path.parent.mkdir(parents=True, exist_ok=True)
rate_limit_logger = logging.getLogger("rate_limit_logger")
rate_limit_logger.setLevel(logging.INFO)
rate_limit_handler = logging.FileHandler(str(rate_limit_log_path), mode="w", encoding="utf-8")
rate_limit_handler.setFormatter(logging.Formatter("[%(asctime)s] %(levelname)s: %(message)s"))
rate_limit_logger.addHandler(rate_limit_handler)

from causaldebug import config
from causaldebug.graph.store import GraphStore
from causaldebug.graph.schema import RootCauseNode, FixNode, FileNode
from causaldebug.injection import CausalDebugSession

logger = logging.getLogger(__name__)

# Gemini 2.5 Flash Token Pricing (per 1M tokens)
COST_PER_1M_INPUT = 0.075
COST_PER_1M_OUTPUT = 0.30


def calculate_api_cost(tokens_input: int, tokens_output: int) -> float:
    """Calculates API cost in USD based on Gemini 2.5 Flash token pricing."""
    cost_in = (tokens_input / 1_000_000.0) * COST_PER_1M_INPUT
    cost_out = (tokens_output / 1_000_000.0) * COST_PER_1M_OUTPUT
    return round(cost_in + cost_out, 6)


def run_benchmark_task(
    task: dict[str, Any],
    condition: str,
    db_path: Path,
    model_name: str = "gemini/gemini-2.5-flash",
) -> dict[str, Any]:
    """
    Executes a REAL Aider run against Gemini API on a target task.
      - condition: "baseline" | "causaldebug" | "structural_only"
    """
    instance_id = task["instance_id"]
    difficulty = task.get("difficulty", "medium")
    target_files = task.get("target_files", [])
    prob_desc = task.get("problem_description", "")
    test_cmd = task.get("test_cmd", "pytest")
    task_dir = Path(task.get("work_dir", "."))

    # Read API Key from environment or .env file (never hardcode)
    env_file = repo_root / ".env"
    if env_file.exists() and "GEMINI_API_KEY" not in os.environ:
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("GEMINI_API_KEY="):
                os.environ["GEMINI_API_KEY"] = line.split("=", 1)[1].strip()

    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if not api_key:
        logger.warning("No GEMINI_API_KEY or OPENAI_API_KEY found in environment!")

    # Configure condition flags
    if condition == "baseline":
        causaldebug_enabled = False
        ablation_mode = "full"
    elif condition == "causaldebug":
        causaldebug_enabled = True
        ablation_mode = "full"
    elif condition == "structural_only":
        causaldebug_enabled = True
        ablation_mode = "structural_only"
    else:
        raise ValueError(f"Unknown condition '{condition}'")

    os.environ["CAUSALDEBUG_ABLATION_MODE"] = ablation_mode

    start_time = time.perf_counter()

    # REAL Aider Execution
    from aider.coders import Coder
    from aider.models import Model
    from aider.io import InputOutput

    io = InputOutput(yes=True)

    # Configure model to point to Gemini endpoint or LiteLLM provider
    main_model = Model(model_name)

    # Initialize Coder instance on target task files
    existing_target_files = [str(task_dir / f) for f in target_files if (task_dir / f).exists()]
    if not existing_target_files:
        existing_target_files = [str(task_dir / f) for f in target_files]

    with CausalDebugSession(
        session_id=f"bench_{condition}_{instance_id}",
        db_path=db_path,
        causaldebug_enabled=causaldebug_enabled,
        ablation_mode=ablation_mode,
    ):
        coder = Coder.create(
            main_model=main_model,
            io=io,
            fnames=existing_target_files,
            auto_commits=False,
        )

        user_prompt = f"Bug Report for {instance_id}:\n{prob_desc}\n\nPlease fix the bug in the code."
        captured_prompt = user_prompt

        api_call_start_iso = datetime.datetime.now().isoformat()
        api_error = False
        error_msg = ""
        try:
            print(f"[{api_call_start_iso}] Initiating Gemini API call for {instance_id} ({condition})...")
            coder.run(user_prompt)
            api_call_end_iso = datetime.datetime.now().isoformat()
            print(f"[{api_call_end_iso}] Completed Gemini API call for {instance_id} ({condition}).")
        except Exception as exc:
            api_call_end_iso = datetime.datetime.now().isoformat()
            api_error = True
            error_msg = f"{type(exc).__name__}: {str(exc)}"
            logger.error("[%s] Aider API Execution Failed for %s: %s", api_call_end_iso, instance_id, error_msg)

    elapsed_time = round(time.perf_counter() - start_time, 2)

    # Capture actual code diff produced by Aider for this task
    produced_diff = ""
    try:
        diff_res = subprocess.run(
            "git diff",
            shell=True,
            cwd=str(task_dir.absolute()),
            capture_output=True,
            text=True,
            timeout=10,
        )
        produced_diff = diff_res.stdout.strip()
    except Exception:
        produced_diff = "No git diff available"

    if not api_error:
        tokens_input = int(getattr(coder, "total_tokens_sent", 0) or getattr(coder, "message_tokens_sent", 0) or 0)
        tokens_output = int(getattr(coder, "total_tokens_received", 0) or getattr(coder, "message_tokens_received", 0) or 0)
        agent_turns = getattr(coder, "num_turns", 1) or 1
    else:
        tokens_input = 0
        tokens_output = 0
        agent_turns = 0

    total_tokens = tokens_input + tokens_output

    # Run REAL test suite verification command (only if API execution did not error out)
    resolved = 0
    test_output = ""
    if not api_error and test_cmd:
        try:
            res = subprocess.run(
                test_cmd,
                shell=True,
                cwd=str(task_dir.absolute()),
                capture_output=True,
                text=True,
                timeout=60,
            )
            resolved = 1 if res.returncode == 0 else 0
            test_output = res.stdout + res.stderr
        except Exception as test_exc:
            logger.warning("Test suite execution failed: %s", test_exc)
            resolved = 0
            test_output = str(test_exc)
    elif api_error:
        test_output = f"API Error Encountered: {error_msg}"
    else:
        test_output = "No test command specified"

    # Save solved bug to GraphStore if CausalDebug was active
    if causaldebug_enabled and resolved == 1:
        store = GraphStore(db_path)
        try:
            for fpath in target_files:
                store.upsert_file(FileNode(path=fpath, session_id=instance_id))

            rc_id = f"rc_{instance_id}"
            store.upsert_root_cause(RootCauseNode(
                rc_id=rc_id,
                description=prob_desc,
                label=prob_desc,
                session_id=instance_id
            ))

            fix_id = f"fix_{instance_id}"
            store.upsert_fix(FixNode(
                fix_id=fix_id,
                diff=f"Fix for {instance_id}",
                diff_text=f"Fix for {instance_id}",
                session_id=instance_id,
                commit_hash=f"commit_{instance_id[:8]}"
            ))

            store.upsert_edge(
                source_id=rc_id,
                target_id=fix_id,
                relation="FIXED_BY",
                source_type="root_causes",
                target_type="fixes"
            )
        finally:
            store.close()

    api_cost = calculate_api_cost(tokens_input, tokens_output)

    return {
        "instance_id": instance_id,
        "condition": condition,
        "difficulty": difficulty,
        "tokens_input": tokens_input,
        "tokens_output": tokens_output,
        "total_tokens": total_tokens,
        "wall_clock_sec": elapsed_time,
        "agent_turns": agent_turns,
        "resolved": resolved,
        "api_cost_usd": api_cost,
        "raw_prompt": captured_prompt,
        "test_output": test_output[:500],
    }


def save_result_row(csv_path: Path, record: dict[str, Any]) -> None:
    """Appends a single result record row to the CSV file."""
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    file_exists = csv_path.exists() and csv_path.stat().st_size > 0

    fieldnames = [
        "instance_id", "condition", "difficulty",
        "tokens_input", "tokens_output", "total_tokens",
        "wall_clock_sec", "agent_turns", "resolved", "api_cost_usd"
    ]

    clean_record = {k: record[k] for k in fieldnames if k in record}

    with open(csv_path, mode="a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        if not file_exists:
            writer.writeheader()
        writer.writerow(clean_record)
