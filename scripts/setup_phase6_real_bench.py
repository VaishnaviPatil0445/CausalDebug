"""
scripts/setup_phase6_real_bench.py
==================================
Creates 5 lightweight, real, executable bug task fixtures for Phase 6 REAL execution.
Each task includes Python source files, a failing test suite, and task metadata.
"""

import sys
import json
from pathlib import Path

repo_root = Path(__file__).parent.parent
py_exe = f'"{sys.executable}"'


def create_task_fixtures():
    bench_dir = repo_root / "data" / "real_bench_tasks"
    bench_dir.mkdir(parents=True, exist_ok=True)

    tasks = [
        {
            "instance_id": "real_task_1_math_zerodiv",
            "repo": "calculator/math",
            "problem_description": "divide(a, b) in math_ops.py raises ZeroDivisionError when b is 0. It should return None instead.",
            "test_cmd": f"{py_exe} -m pytest tests/test_math.py",
            "target_files": ["calculator/math_ops.py"],
            "difficulty": "easy",
            "work_dir": str((bench_dir / "task_1").absolute()),
            "files": {
                "calculator/__init__.py": "",
                "calculator/math_ops.py": "def divide(a, b):\n    return a / b\n",
                "tests/__init__.py": "",
                "tests/test_math.py": "from calculator.math_ops import divide\n\ndef test_divide():\n    assert divide(10, 2) == 5.0\n    assert divide(5, 0) is None\n",
            }
        },
        {
            "instance_id": "real_task_2_str_urlencode",
            "repo": "utils/strings",
            "problem_description": "url_encode(text) in string_utils.py raises AttributeError when text is None. It should return empty string '' for None.",
            "test_cmd": f"{py_exe} -m pytest tests/test_strings.py",
            "target_files": ["utils/string_utils.py"],
            "difficulty": "easy",
            "work_dir": str((bench_dir / "task_2").absolute()),
            "files": {
                "utils/__init__.py": "",
                "utils/string_utils.py": "import urllib.parse\n\ndef url_encode(text):\n    return urllib.parse.quote(text)\n",
                "tests/__init__.py": "",
                "tests/test_strings.py": "from utils.string_utils import url_encode\n\ndef test_url_encode():\n    assert url_encode('hello world') == 'hello%20world'\n    assert url_encode(None) == ''\n",
            }
        },
        {
            "instance_id": "real_task_3_json_empty",
            "repo": "parser/json",
            "problem_description": "parse_json_string(raw_json) in json_parser.py raises json.decoder.JSONDecodeError on empty string ''. It should return {} for empty string.",
            "test_cmd": f"{py_exe} -m pytest tests/test_json.py",
            "target_files": ["parser/json_parser.py"],
            "difficulty": "easy",
            "work_dir": str((bench_dir / "task_3").absolute()),
            "files": {
                "parser/__init__.py": "",
                "parser/json_parser.py": "import json\n\ndef parse_json_string(raw_json):\n    return json.loads(raw_json)\n",
                "tests/__init__.py": "",
                "tests/test_json.py": "from parser.json_parser import parse_json_string\n\ndef test_parse_json():\n    assert parse_json_string('{\"key\": \"val\"}') == {'key': 'val'}\n    assert parse_json_string('') == {}\n",
            }
        },
        {
            "instance_id": "real_task_4_dict_merge",
            "repo": "utils/dicts",
            "problem_description": "deep_merge(dict1, dict2) in dict_utils.py fails when dict1 is None. It should return a copy of dict2 if dict1 is None.",
            "test_cmd": f"{py_exe} -m pytest tests/test_dict.py",
            "target_files": ["utils/dict_utils.py"],
            "difficulty": "medium",
            "work_dir": str((bench_dir / "task_4").absolute()),
            "files": {
                "utils/__init__.py": "",
                "utils/dict_utils.py": "def deep_merge(dict1, dict2):\n    res = dict1.copy()\n    res.update(dict2 or {})\n    return res\n",
                "tests/__init__.py": "",
                "tests/test_dict.py": "from utils.dict_utils import deep_merge\n\ndef test_deep_merge():\n    assert deep_merge({'a': 1}, {'b': 2}) == {'a': 1, 'b': 2}\n    assert deep_merge(None, {'b': 2}) == {'b': 2}\n",
            }
        },
        {
            "instance_id": "real_task_5_regex_anchor",
            "repo": "validators/regex",
            "problem_description": "validate_username(name) in regex_val.py accepts trailing newlines because pattern uses '$' instead of '\\Z'. Change pattern anchor to '\\Z'.",
            "test_cmd": f"{py_exe} -m pytest tests/test_val.py",
            "target_files": ["validators/regex_val.py"],
            "difficulty": "medium",
            "work_dir": str((bench_dir / "task_5").absolute()),
            "files": {
                "validators/__init__.py": "",
                "validators/regex_val.py": "import re\n\ndef validate_username(name):\n    pattern = r'^[a-zA-Z0-9_]+$'\n    return bool(re.match(pattern, name))\n",
                "tests/__init__.py": "",
                "tests/test_val.py": "from validators.regex_val import validate_username\n\ndef test_validate_username():\n    assert validate_username('john_doe') is True\n    assert validate_username('john_doe\\n') is False\n",
            }
        }
    ]

    for t in tasks:
        tdir = Path(t["work_dir"])
        tdir.mkdir(parents=True, exist_ok=True)

        for rel_file, content in t["files"].items():
            fpath = tdir / rel_file
            fpath.parent.mkdir(parents=True, exist_ok=True)
            fpath.write_text(content, encoding="utf-8")

    subsample_file = repo_root / "data" / "swebench_subsample_5.json"
    clean_tasks = [{k: v for k, v in t.items() if k != "files"} for t in tasks]
    subsample_file.write_text(json.dumps(clean_tasks, indent=2), encoding="utf-8")
    print(f"Created {len(clean_tasks)} real task fixtures in {bench_dir}")
    print(f"Saved task metadata to {subsample_file}")


if __name__ == "__main__":
    create_task_fixtures()
