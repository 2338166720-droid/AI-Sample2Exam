from agent.parse_agent import ParseAgent
from core.knowledge_input import resolve_kp_value, resolve_kp_values


def test_resolve_natural_language_knowledge_points():
    values = resolve_kp_value(
        "我想要考察数据结构B+树的知识点和计算机组成原理的编码知识点"
    )
    assert [(item.kp_id, item.kp_name) for item in values] == [
        ("KP-018", "B树与B+树"),
        ("KP-040", "指令格式"),
    ]


def test_resolve_values_keeps_order_and_deduplicates():
    values = resolve_kp_values(["KP-018", "B+树", "链表"])
    assert [(item.kp_id, item.kp_name) for item in values] == [
        ("KP-018", "B树与B+树"),
        ("KP-003", "单链表基本操作"),
    ]


def test_resolve_alias_containing_separator_before_segmenting():
    values = resolve_kp_value("进程和线程")
    assert [(item.kp_id, item.kp_name) for item in values] == [
        ("KP-054", "进程与线程")
    ]


def test_resolve_manual_phrases_and_typos():
    sorting = resolve_kp_value("我想要考察数据结构排序知识点")
    semaphore = resolve_kp_value("信息量机制")
    topological = resolve_kp_value("拓扑排序知识点")
    binary_sort_tree = resolve_kp_value("二叉排序树知识点")
    assert [(item.kp_id, item.kp_name) for item in sorting] == [
        ("KP-026", "排序算法比较")
    ]
    assert [(item.kp_id, item.kp_name) for item in semaphore] == [
        ("KP-059", "信号量机制")
    ]
    assert [(item.kp_id, item.kp_name) for item in topological] == [
        ("KP-023", "拓扑排序")
    ]
    assert [(item.kp_id, item.kp_name) for item in binary_sort_tree] == [
        ("KP-016", "二叉排序树")
    ]


def test_sample_analysis_reports_source_question_numbers():
    exam_text = """
一、单项选择题
第01〜02小题，每小题2分。
01. 下列关于时间复杂度的说法，正确的是（ ）。
A. 常数时间为 O(1) B. 线性时间为 O(n) C. 平方时间为 O(n^2) D. 对数时间为 O(log n)
02. 下列关于时间复杂度的说法，错误的是（ ）。
A. 常数时间为 O(1) B. 线性时间为 O(n) C. 平方时间为 O(n^2) D. 对数时间为 O(log n)

二、综合应用题
第03〜04小题，共20分。
03. （10分）请设计算法遍历无向图，并分析时间复杂度。
04. （10分）请说明请求分页系统中缺页中断的处理过程。
"""
    result = ParseAgent().analyze_text(exam_text)
    single_rows = result["knowledge_point_distribution_by_type"]["single_choice"]
    comprehensive_rows = result["knowledge_point_distribution_by_type"][
        "short_answer"
    ]
    assert single_rows[0]["question_numbers"] == [1, 2]
    comprehensive_numbers = sorted(
        number
        for row in comprehensive_rows
        for number in row["question_numbers"]
    )
    assert comprehensive_numbers == [3, 4]
    assert all("question_numbers" in row for row in result["kp_candidates"])
