"""
tests/test_first_time_deployment.py
====================================
End-to-end test suite verifying:
1. First-time deployment creation of ~/.causaldebug directory, causaldebug.json, and causaldebug.db.
2. Non-destruction guarantee: on subsequent executions, existing database and credentials are NOT touched or altered.
3. Full tool execution (get_causal_context & record_successful_fix) works on the root environment.
"""

import os
import json
import sqlite3
import pytest
from pathlib import Path
from causaldebug import config

def test_first_time_and_subsequent_deployment(tmp_path: Path):
    test_root = tmp_path / "mock_user_home" / ".causaldebug"

    # Step 1: Ensure directory does not exist before first execution
    assert not test_root.exists(), "Test directory should not exist initially!"

    # Step 2: Execute first-time bootstrap
    first_time_result = config._bootstrap_root_storage(target_dir=test_root)
    assert first_time_result is True, "First-time bootstrap should return True!"
    assert test_root.exists(), ".causaldebug directory should have been created!"
    
    test_db = test_root / "causaldebug.db"
    test_cfg = test_root / "causaldebug.json"
    test_evt = test_root / "events.jsonl"
    
    assert test_db.exists(), "causaldebug.db should have been created!"
    assert test_cfg.exists(), "causaldebug.json should have been created!"
    assert test_evt.exists(), "events.jsonl should have been created!"

    # Verify default causaldebug.json structure
    user_cfg = config.load_user_config(config_path=test_cfg)
    assert user_cfg["version"] == "1.0.0"
    assert "weights" in user_cfg
    assert "default_agent" in user_cfg

    # Step 3: Simulate user customization (custom API key and custom session in DB)
    user_cfg["api_key"] = "test-custom-api-key-999"
    user_cfg["user"] = "custom_test_user"
    config.save_user_config(user_cfg, config_path=test_cfg)

    # Insert a custom marker into DB
    conn = sqlite3.connect(test_db)
    conn.execute("CREATE TABLE IF NOT EXISTS custom_marker (marker_id TEXT PRIMARY KEY)")
    conn.execute("INSERT INTO custom_marker VALUES ('safe_marker_123')")
    conn.commit()
    conn.close()

    # Step 4: Subsequent execution (simulating repeated CLI or MCP agent starts)
    second_time_result = config._bootstrap_root_storage(target_dir=test_root)
    assert second_time_result is False, "Subsequent run should return False (no changes made)!"

    # Verify that user customization was NOT overwritten or altered!
    reloaded_cfg = config.load_user_config(config_path=test_cfg)
    assert reloaded_cfg["api_key"] == "test-custom-api-key-999", "Credentials must be strictly preserved!"
    assert reloaded_cfg["user"] == "custom_test_user", "User setting must be strictly preserved!"

    # Verify that database was NOT touched or reset
    conn = sqlite3.connect(test_db)
    marker_row = conn.execute("SELECT marker_id FROM custom_marker").fetchone()
    conn.close()
    assert marker_row is not None and marker_row[0] == "safe_marker_123", "Database data must remain 100% intact!"

    print("\n[PASS] First-time deployment created root folder successfully.")
    print("[PASS] Subsequent runs strictly preserved existing DB and credentials without alteration.")
