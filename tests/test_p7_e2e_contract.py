from app.question_bank import FrozenQuestionBank, question_bank
from core.week2_models import ComposeParameters


def test_allocate_counts_normalizes_to_available_types_with_largest_remainder():
    counts = FrozenQuestionBank.allocate_counts(
        47,
        {"单选题": 0.85, "综合应用题": 0.15},
        ["单选题"],
    )
    assert counts == {"单选题": 47}

    subject_counts = FrozenQuestionBank.allocate_counts(
        10,
        {
            "数据结构": 0.25,
            "计算机组成原理": 0.25,
            "操作系统": 0.25,
            "计算机网络": 0.25,
        },
        ["操作系统", "数据结构", "计算机组成原理", "计算机网络"],
    )
    assert subject_counts == {
        "数据结构": 3,
        "计算机组成原理": 2,
        "操作系统": 3,
        "计算机网络": 2,
    }
    assert sum(subject_counts.values()) == 10


def test_mvp_compose_uses_chinese_type_ratio_and_scores():
    params = ComposeParameters(
        paper_title="P7 E2E 默认组卷卷",
        total_score=20,
        question_count=10,
        subject_ratios={
            "数据结构": 0.25,
            "计算机组成原理": 0.25,
            "操作系统": 0.25,
            "计算机网络": 0.25,
        },
        question_type_ratios={"单选题": 1.0, "综合应用题": 0.0},
        difficulty_distribution={"easy": 0.2, "medium": 0.6, "hard": 0.2},
        score_per_type={"单选题": 2},
        seed=2026,
    )
    result = question_bank.compose(params, {})
    assert result.question_count_requested == 10
    assert result.question_count_actual == 10
    assert result.total_score_requested == 20
    assert result.total_score_actual == 20.0
    assert result.actual_type_distribution == {"单选题": 10}
    assert result.actual_subject_distribution == {
        "数据结构": 3,
        "计算机组成原理": 2,
        "操作系统": 3,
        "计算机网络": 2,
    }
    checks = {item.name: item for item in result.constraint_report}
    for name in ("题量", "总分", "四科分布", "题型分布"):
        assert checks[name].passed is True
    assert checks["四科分布"].expected == result.actual_subject_distribution
    assert all(not item.is_placeholder for item in result.selected_items)
