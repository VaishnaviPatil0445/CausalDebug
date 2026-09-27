"""
scripts/run_opencode_session.py
===============================
A complete, standalone OpenCode Autonomous Coding Agent powered by CausalDebug.
100% independent of Aider!

Agent Loop Workflow:
1. Load Task / Bug Report
2. Check Causal Knowledge Graph for past fixes (CausalAgent.retrieve_context)
3. Call LLM (via LiteLLM / Gemini 2.5 Flash) with the compact causal prompt
4. Apply code edits to target files
5. Run test verification command (pytest)
6. If tests pass, record the fix into the Knowledge Graph (CausalAgent.record_fix)
7. Report token usage, resolution status, and graph update confirmation!
"""

import os
import sys
import json
import time
import subprocess
from pathlib import Path

# Force UTF-8 stdout encoding
os.environ["PYTHONUTF8"] = "1"
os.environ["PYTHONIOENCODING"] = "utf-8"

repo_root = Path(__file__).parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from causaldebug.api import CausalAgent
import litellm

# Ensure GEMINI_API_KEY is available from .env
env_file = repo_root / ".env"
if env_file.exists() and "GEMINI_API_KEY" not in os.environ:
    for line in env_file.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("GEMINI_API_KEY="):
            os.environ["GEMINI_API_KEY"] = line.split("=", 1)[1].strip()

from scripts.setup_phase6_hard_bench import create_hard_task_fixtures
from scripts.run_and_save_all import reset_task_files


def run_opencode_agent(
    task_id: str = "hard_task_1",
    model: str = "gemini/gemini-2.5-flash",
    use_causaldebug: bool = True,
):
    create_hard_task_fixtures()

    print("=" * 80)
    print(f"=== OPENCODE AUTONOMOUS CODING AGENT ===")
    print(f"   Task:           {task_id}")
    print(f"   Model:          {model}")
    print(f"   Causal Memory:  {'ENABLED (CausalDebug)' if use_causaldebug else 'DISABLED (Pure Zero-Shot)'}")
    print("=" * 80)

    # 1. Load Task Details
    tasks_file = repo_root / "data" / "swebench_subsample_5.json"
    tasks = json.loads(tasks_file.read_text(encoding="utf-8"))
    task = next((t for t in tasks if task_id in t["instance_id"]), tasks[0])
    
    reset_task_files(task)

    work_dir = repo_root / task["work_dir"]
    target_files = task["target_files"]
    problem_desc = task["problem_description"]
    test_cmd = task["test_cmd"]

    print(f"\n[Step 1] Loading Problem Description:")
    print(f"   Target Files: {target_files}")
    print(f"   Description:  {problem_desc[:160]}...")

    # 2. Causal Retrieval Phase (via Universal CausalAgent SDK)
    causal_context = ""
    db_path = repo_root / "data" / "real_causaldebug_bench.db"
    
    causal = CausalAgent(db_path=db_path)
    
    if use_causaldebug:
        print("\n[Step 2] Querying Causal Knowledge Graph for past fixes...")
        causal_context = causal.retrieve_context(
            error_message=problem_desc,
            current_file=target_files[0] if target_files else "",
            top_k=2,
            max_tokens=400,
        )
        if causal_context:
            print("   -> Found relevant historical debugging advice:")
            for line in causal_context.splitlines()[:5]:
                print(f"      {line}")
        else:
            print("   -> No prior fixes found in graph. Proceeding with pure exploration.")
    else:
        print("\n[Step 2] Causal Memory disabled (Baseline condition).")

    # 3. Construct System & User Prompts
    system_prompt = (
        "You are OpenCode, an expert autonomous software engineer.\n"
        "Your task is to fix the reported bug across the project files.\n"
        "Provide the corrected code for whichever file(s) need changes, using this format:\n"
        "FILE: path/to/file.py\n"
        "```python\n"
        "# complete updated file content\n"
        "```\n"
    )
    if causal_context:
        system_prompt += f"\n{causal_context}\n"

    # Read all relevant file contents
    file_snippets = []
    file_backups = {}
    for frel in target_files:
        fpath = work_dir / frel
        if fpath.exists():
            content = fpath.read_text(encoding="utf-8")
            file_snippets.append(f"File: {frel}\n```python\n{content}\n```")
            file_backups[fpath] = content

    user_prompt = (
        f"Problem Description:\n{problem_desc}\n\n"
        f"Relevant Files in Project:\n" + "\n\n".join(file_snippets) + "\n\n"
        f"Please provide the corrected file(s) to fix the bug:"
    )

    # 4. LLM Generation Call with automatic model fallback & rate-limit retry
    candidate_models = [model]
    for fallback in ["gemini/gemini-2.5-flash", "gemini/gemini-flash-latest", "gemini/gemini-3.5-flash"]:
        if fallback not in candidate_models:
            candidate_models.append(fallback)

    print(f"\n[Step 3] Calling LLM ({model})...")
    start_time = time.perf_counter()
    response = None

    for active_model in candidate_models:
        try:
            print(f"   -> Sending generation request to {active_model}...")
            response = litellm.completion(
                model=active_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.2,
            )
            model = active_model
            break
        except Exception as exc:
            err_str = str(exc)
            if "429" in err_str or "RateLimit" in type(exc).__name__:
                print(f"   ⚠️ Model {active_model} rate limited / quota exhausted. Trying next model...")
                time.sleep(2)
                continue
            else:
                raise exc

    if response is None:
        raise RuntimeError("All candidate LLM models encountered rate limits or errors.")

    duration = time.perf_counter() - start_time
    
    tokens_in = response.usage.prompt_tokens
    tokens_out = response.usage.completion_tokens
    total_tokens = response.usage.total_tokens
    raw_reply = response.choices[0].message.content

    print(f"   -> Completed in {duration:.2f}s! Tokens: {total_tokens} (In: {tokens_in}, Out: {tokens_out})")

    # 5. Extract & Apply Fix to matching files
    print(f"\n[Step 4] Applying generated patches to repository files...")
    import re
    # Match blocks like: FILE: path\n```python\n...\n```
    blocks = re.findall(r"FILE:\s*([^\r\n]+)\s*```(?:python)?\s*(.*?)\s*```", raw_reply, re.DOTALL | re.IGNORECASE)
    
    if not blocks:
        # Fallback: if only one code block was returned, patch the first file or config file
        if "```python" in raw_reply:
            code = raw_reply.split("```python")[1].split("```")[0].strip()
            target_p = work_dir / target_files[-1] if "MAX_TIMEOUT" in code else work_dir / target_files[0]
            blocks = [(target_p.name, code)]
        elif "```" in raw_reply:
            code = raw_reply.split("```")[1].split("```")[0].strip()
            blocks = [(target_files[0], code)]

    for filename, code in blocks:
        filename = filename.strip()
        matched_path = None
        for fp in file_backups.keys():
            if fp.name == Path(filename).name or str(fp).endswith(filename):
                matched_path = fp
                break
        if not matched_path:
            matched_path = work_dir / filename

        if matched_path:
            print(f"   -> Patching: {matched_path.name}")
            matched_path.parent.mkdir(parents=True, exist_ok=True)
            matched_path.write_text(code.strip() + "\n", encoding="utf-8")

    # 6. Run Test Verification Suite
    print(f"\n[Step 5] Running test suite: `{test_cmd}`...")
    test_run = subprocess.run(
        test_cmd,
        shell=True,
        cwd=str(work_dir.absolute()),
        capture_output=True,
        text=True,
        timeout=30,
    )

    resolved = (test_run.returncode == 0)
    print(f"   -> Test Result: {'PASSED (Bug Resolved!)' if resolved else 'FAILED'}")

    # 7. Causal Learning Phase: Update Knowledge Graph if Resolved
    if resolved:
        print("\n[Step 6] Storing verified fix into Causal Knowledge Graph...")
        rec = causal.record_fix(
            error_message=problem_desc,
            fixed_files=target_files,
            diff=f"OpenCode fix for {task_id}",
            root_cause_explanation=f"Resolved {task_id} via OpenCode agent",
            session_id=f"opencode_{task_id}",
        )
        print(f"   -> Fix recorded with ID: {rec['fix_id']}")
        print(f"   -> Knowledge Graph updated in: {db_path.name}")
    else:
        print("\n[Step 6] Tests did not pass. Reverting files to original state...")
        for fp, orig in file_backups.items():
            fp.write_text(orig, encoding="utf-8")

    causal.close()

    print("\n" + "=" * 80)
    print("📊 OPENCODE SESSION SUMMARY:")
    print(f"   Resolved:       {resolved}")
    print(f"   Total Tokens:   {total_tokens}")
    print(f"   Latency:        {duration:.2f}s")
    print(f"   Graph Memory:   {'Updated with new fix' if resolved else 'Unchanged'}")
    print("=" * 80)
    return resolved


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Run an OpenCode session with CausalDebug")
    parser.add_argument("--task", type=str, default="hard_task_1", help="Task ID (e.g. hard_task_1)")
    parser.add_argument("--model", type=str, default="gemini/gemini-2.5-flash", help="LLM model name")
    parser.add_argument("--no-causal", action="store_true", help="Disable CausalDebug memory (run as pure baseline)")
    args = parser.parse_args()

    run_opencode_agent(
        task_id=args.task,
        model=args.model,
        use_causaldebug=(not args.no_causal),
    )
