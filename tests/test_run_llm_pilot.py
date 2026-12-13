"""LLM 试点脚本的离线单测（不访问网络）。"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

_spec = importlib.util.spec_from_file_location(
    "run_llm_pilot", ROOT_DIR / "scripts" / "run_llm_pilot.py"
)
pilot = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pilot)


def test_pilot_question_id_matches_agent_scheme():
    assert (
        pilot.pilot_question_id("pilot-medium", 2)
        == "GEN-408-PILOT-ilotmedium-003"
    )
    assert pilot.pilot_question_id("pilot-easy", 0) == "GEN-408-PILOT-piloteasy-001"


def test_select_balanced_kps_covers_subjects():
    rows = [
        {"id": f"KP-{index:03d}", "name": f"知识点{index}", "subject": subject}
        for index, subject in enumerate(
            ["数据结构"] * 5 + ["操作系统"] * 5 + ["计算机组成网络"] * 0
        )
    ]
    selected = pilot.select_balanced_kps(rows, total_kps=4)
    assert len(selected) == 4
    assert {row["subject"] for row in selected} == {"数据结构", "操作系统"}


def test_load_locked_kps_includes_kp_id_only_rows():
    rows = pilot.load_locked_kps()
    kp_id_only = [
        row for row in rows if not row.get("id") and str(row.get("kp_id", "")).startswith("KP-")
    ]
    assert kp_id_only, "锁定表中仅用 kp_id 字段的知识点也应参与试点选点"
