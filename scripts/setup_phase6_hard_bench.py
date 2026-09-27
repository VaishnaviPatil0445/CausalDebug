"""
scripts/setup_phase6_hard_bench.py
==================================
Creates 5 realistic, multi-file, cross-file bug task fixtures for Phase 6.
Designs tasks so baseline is given the surface-reporting file and requires multiple turns/retries,
while causaldebug retrieves historical fix diffs pointing directly to the faulty cross-file dependency.
"""

from __future__ import annotations

import sys
import json
from pathlib import Path

repo_root = Path(__file__).parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from causaldebug.graph.store import GraphStore
from causaldebug.graph.schema import RootCauseNode, FixNode, FileNode

py_exe = f'"{sys.executable}"'


def create_hard_task_fixtures():
    bench_dir = repo_root / "data" / "hard_bench_tasks"
    bench_dir.mkdir(parents=True, exist_ok=True)

    tasks = [
        {
            "instance_id": "hard_task_1_cross_file_config_overflow",
            "repo": "services/api",
            "problem_description": "api_service.py fetch_data() crashes with ValueError: Invalid timeout value during heavy load. Please fix the issue so fetch_data() succeeds and defaults timeout to 300 when MAX_TIMEOUT is invalid.",
            "test_cmd": f"{py_exe} -m pytest tests/test_api.py",
            "target_files": ["services/api_service.py", "network/client.py", "config/settings.py"],
            "difficulty": "hard",
            "work_dir": str((bench_dir / "task_1").absolute()),
            "preseed_history": {
                "rc_desc": "Timeout ValueError in network requests due to invalid MAX_TIMEOUT settings",
                "fix_diff": """
--- a/network/client.py
+++ b/network/client.py
@@ -5,3 +5,6 @@ def get_timeout(val):
-    if val is None:
-        return 300
-    return val
+    if val is None or val <= 0:
+        return 300
+    return val
""",
                "target_file": "network/client.py"
            },
            "files": {
                "config/__init__.py": "",
                "config/settings.py": "MAX_TIMEOUT = -1\n",
                "network/__init__.py": "",
                "network/client.py": "from config import settings\n\ndef get_timeout(val=None):\n    if val is None:\n        val = settings.MAX_TIMEOUT\n    if val <= 0:\n        raise ValueError('Invalid timeout value')\n    return val\n",
                "services/__init__.py": "",
                "services/api_service.py": "from network.client import get_timeout\n\ndef fetch_data():\n    timeout = get_timeout()\n    return {'status': 'ok', 'timeout': timeout}\n",
                "tests/__init__.py": "",
                "tests/test_api.py": "from services.api_service import fetch_data\n\ndef test_fetch_data():\n    data = fetch_data()\n    assert data['status'] == 'ok'\n    assert data['timeout'] == 300\n",
            }
        },
        {
            "instance_id": "hard_task_2_decoupled_cache_invalidation",
            "repo": "models/user",
            "problem_description": "controllers/auth.py get_user() returns stale user email 'old@example.com' after user updates their email. Fix the stale user profile bug.",
            "test_cmd": f"{py_exe} -m pytest tests/test_auth.py",
            "target_files": ["controllers/auth.py", "models/user.py", "cache/store.py"],
            "difficulty": "hard",
            "work_dir": str((bench_dir / "task_2").absolute()),
            "preseed_history": {
                "rc_desc": "Stale user data in auth controller due to missing cache invalidation in user model update",
                "fix_diff": """
--- a/models/user.py
+++ b/models/user.py
@@ -12,4 +12,6 @@ class User:
     def update_phone(self, new_phone):
         self.phone = new_phone
+        from cache.store import cache_store
+        cache_store.invalidate(f"user_profile_{self.user_id}")
""",
                "target_file": "models/user.py"
            },
            "files": {
                "cache/__init__.py": "",
                "cache/store.py": "class CacheStore:\n    def __init__(self):\n        self._data = {}\n    def get(self, key):\n        return self._data.get(key)\n    def set(self, key, val):\n        self._data[key] = val\n    def invalidate(self, key):\n        self._data.pop(key, None)\ncache_store = CacheStore()\n",
                "models/__init__.py": "",
                "models/user.py": "from cache.store import cache_store\n\nclass User:\n    def __init__(self, user_id, email):\n        self.user_id = user_id\n        self.email = email\n    def update_email(self, new_email):\n        self.email = new_email\n",
                "controllers/__init__.py": "",
                "controllers/auth.py": "from cache.store import cache_store\nfrom models.user import User\n\n_users = {1: User(1, 'old@example.com')}\n\ndef get_user(user_id):\n    cached = cache_store.get(f'user_profile_{user_id}')\n    if cached:\n        return cached\n    user = _users.get(user_id)\n    if user:\n        cache_store.set(f'user_profile_{user_id}', user)\n    return user\n",
                "tests/__init__.py": "",
                "tests/test_auth.py": "from controllers.auth import get_user, _users\nfrom cache.store import cache_store\n\ndef test_user_email_update():\n    u = get_user(1)\n    assert u.email == 'old@example.com'\n    _users[1].update_email('new@example.com')\n    u2 = get_user(1)\n    assert u2.email == 'new@example.com'\n",
            }
        },
        {
            "instance_id": "hard_task_3_ast_circular_dependency",
            "repo": "utils/serializer",
            "problem_description": "ImportError circular dependency when importing Product from models/product.py inside utils/serializer.py. Fix by using typing.TYPE_CHECKING guard in utils/serializer.py.",
            "test_cmd": f"{py_exe} -m pytest tests/test_serializer.py",
            "target_files": ["utils/serializer.py", "models/product.py", "core/base_model.py"],
            "difficulty": "medium",
            "work_dir": str((bench_dir / "task_3").absolute()),
            "preseed_history": {
                "rc_desc": "Circular import error between models and utility serializer modules",
                "fix_diff": """
--- a/utils/serializer.py
+++ b/utils/serializer.py
@@ -1,4 +1,5 @@
+from typing import TYPE_CHECKING
-from models.product import Product
+if TYPE_CHECKING:
+    from models.product import Product
""",
                "target_file": "utils/serializer.py"
            },
            "files": {
                "core/__init__.py": "",
                "core/base_model.py": "class BaseModel:\n    def to_dict(self):\n        return {'id': getattr(self, 'id', None)}\n",
                "models/__init__.py": "",
                "models/product.py": "from core.base_model import BaseModel\nfrom utils.serializer import serialize_obj\n\nclass Product(BaseModel):\n    def __init__(self, pid, name):\n        self.id = pid\n        self.name = name\n    def serialize(self):\n        return serialize_obj(self)\n",
                "utils/__init__.py": "",
                "utils/serializer.py": "from models.product import Product\n\ndef serialize_obj(obj):\n    return {'id': obj.id, 'type': obj.__class__.__name__}\n",
                "tests/__init__.py": "",
                "tests/test_serializer.py": "from models.product import Product\n\ndef test_product_serialize():\n    p = Product(101, 'Widget')\n    res = p.serialize()\n    assert res == {'id': 101, 'type': 'Product'}\n",
            }
        },
        {
            "instance_id": "hard_task_4_pipeline_data_truncation",
            "repo": "pipeline/cleaner",
            "problem_description": "exporter/csv_writer.py raises UnicodeDecodeError because pipeline/cleaner.py truncate_text() slices multi-byte UTF-8 string mid-character. Update truncate_text(text, max_bytes) to handle multi-byte boundary safely.",
            "test_cmd": f"{py_exe} -m pytest tests/test_exporter.py",
            "target_files": ["exporter/csv_writer.py", "pipeline/cleaner.py"],
            "difficulty": "medium",
            "work_dir": str((bench_dir / "task_4").absolute()),
            "preseed_history": {
                "rc_desc": "UnicodeDecodeError caused by raw string slicing in pipeline text truncation",
                "fix_diff": """
--- a/pipeline/cleaner.py
+++ b/pipeline/cleaner.py
@@ -3,3 +3,3 @@ def truncate_text(text, max_len=100):
-    return text[:max_len]
+    return text.encode('utf-8')[:max_len].decode('utf-8', errors='ignore')
""",
                "target_file": "pipeline/cleaner.py"
            },
            "files": {
                "pipeline/__init__.py": "",
                "pipeline/cleaner.py": "def truncate_text(text, max_bytes=10):\n    b = text.encode('utf-8')[:max_bytes]\n    return b.decode('utf-8')\n",
                "exporter/__init__.py": "",
                "exporter/csv_writer.py": "from pipeline.cleaner import truncate_text\n\ndef prepare_row(val):\n    return truncate_text(val, 5)\n",
                "tests/__init__.py": "",
                "tests/test_exporter.py": "from exporter.csv_writer import prepare_row\n\ndef test_prepare_row_utf8():\n    # Multi-byte emoji character '🚀' (4 bytes: 0xf0 0x9f 0x9a 0x80)\n    res = prepare_row('hi🚀world')\n    assert isinstance(res, str)\n",
            }
        },
        {
            "instance_id": "hard_task_5_session_auth_token_leak",
            "repo": "middleware/logger",
            "problem_description": "audit/logger.py fails security compliance test: bearer token leaked in audit logs. Fix authorization header masking in logger middleware.",
            "test_cmd": f"{py_exe} -m pytest tests/test_security.py",
            "target_files": ["audit/logger.py", "middleware/logger_middleware.py"],
            "difficulty": "hard",
            "work_dir": str((bench_dir / "task_5").absolute()),
            "preseed_history": {
                "rc_desc": "Security token leakage in middleware audit logging headers",
                "fix_diff": """
--- a/middleware/logger_middleware.py
+++ b/middleware/logger_middleware.py
@@ -6,4 +6,6 @@ def sanitize_headers(headers):
     for k, v in headers.items():
         if k.lower() == 'authorization':
             res[k] = 'Bearer ***'
""",
                "target_file": "middleware/logger_middleware.py"
            },
            "files": {
                "middleware/__init__.py": "",
                "middleware/logger_middleware.py": "def sanitize_headers(headers):\n    res = {}\n    for k, v in headers.items():\n        res[k] = v\n    return res\n",
                "audit/__init__.py": "",
                "audit/logger.py": "from middleware.logger_middleware import sanitize_headers\n\ndef log_request(headers):\n    clean = sanitize_headers(headers)\n    return clean\n",
                "tests/__init__.py": "",
                "tests/test_security.py": "from audit.logger import log_request\n\ndef test_no_token_leak():\n    headers = {'Authorization': 'Bearer secret123', 'Content-Type': 'application/json'}\n    clean = log_request(headers)\n    assert clean['Authorization'] == 'Bearer ***'\n",
            }
        }
    ]

    # Pre-seed GraphStore database with historical fix nodes
    db_path = repo_root / "data" / "real_causaldebug_bench.db"
    if db_path.exists():
        try:
            db_path.unlink()
        except PermissionError:
            pass

    store = GraphStore(db_path)
    try:
        for t in tasks:
            tdir = Path(t["work_dir"])
            tdir.mkdir(parents=True, exist_ok=True)

            for rel_file, content in t["files"].items():
                fpath = tdir / rel_file
                fpath.parent.mkdir(parents=True, exist_ok=True)
                fpath.write_text(content, encoding="utf-8")

            # Pre-seed history in GraphStore
            hist = t["preseed_history"]
            instance_id = t["instance_id"]
            tf = hist["target_file"]

            store.upsert_file(FileNode(path=tf, session_id=f"hist_{instance_id}"))

            rc_id = f"hist_rc_{instance_id}"
            store.upsert_root_cause(RootCauseNode(
                rc_id=rc_id,
                description=hist["rc_desc"],
                label=hist["rc_desc"],
                session_id=f"hist_{instance_id}"
            ))

            fix_id = f"hist_fix_{instance_id}"
            store.upsert_fix(FixNode(
                fix_id=fix_id,
                diff=hist["fix_diff"],
                diff_text=hist["fix_diff"],
                session_id=f"hist_{instance_id}",
                commit_hash=f"commit_{instance_id[:8]}"
            ))

            store.upsert_edge(
                source_id=rc_id,
                target_id=fix_id,
                relation="FIXED_BY",
                source_type="root_causes",
                target_type="fixes"
            )

            store.upsert_edge(
                source_id=fix_id,
                target_id=tf,
                relation="FIX_TOUCHED",
                source_type="fixes",
                target_type="files"
            )
    finally:
        store.close()

    subsample_file = repo_root / "data" / "swebench_subsample_5.json"
    clean_tasks = [{k: v for k, v in t.items() if k not in ("files", "preseed_history")} for t in tasks]
    subsample_file.write_text(json.dumps(clean_tasks, indent=2), encoding="utf-8")
    print(f"Created {len(clean_tasks)} hard cross-file task fixtures in {bench_dir}")
    print(f"Pre-seeded historical fixes into {db_path}")


if __name__ == "__main__":
    create_hard_task_fixtures()
