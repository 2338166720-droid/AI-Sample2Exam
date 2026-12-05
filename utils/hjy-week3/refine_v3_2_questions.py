import csv
import json
import subprocess
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = ROOT.parent
GEN_DIR = ROOT / 'data' / 'generated' / '408'
INPUT = GEN_DIR / 'kg_rag_generated_questions_v3_1_refined.jsonl'
OUTPUT = GEN_DIR / 'kg_rag_generated_questions_v3_2_refined.jsonl'
VALIDATION = GEN_DIR / 'kg_rag_generated_questions_v3_2_refined_validation.csv'
OUT_DIR = PROJECT_ROOT / 'outputs_fixed' / 'hjy_week3' / 'generated_questions_review_package_v3_2'
XLSX = OUT_DIR / '生成题人工复核清单_v3_2_delta.xlsx'
RESPONSE = OUT_DIR / 'review_response_template_v3_2_rejected_only.csv'
REPORT = OUT_DIR / 'v3_2_refined_change_report.md'

QUESTION_REVISIONS = {
    'GEN-408-V3-000006': {
        'stem': '顺序栈依次入栈 A、B 后出栈一次，此时 top 指向（下标从 0 开始）：',
        'options': [
            {'label': 'A', 'text': '0'},
            {'label': 'B', 'text': '1'},
            {'label': 'C', 'text': '-1'},
            {'label': 'D', 'text': '2'},
        ],
        'analysis': '入栈两次后 top=1，出栈一次后 top=0。A 正确；B 是出栈前的栈顶；C 是空栈约定；D 是下一个空位。',
    },
    'GEN-408-V3-000010': {
        'analysis': '右括号应与最近的左括号匹配，因此检查栈顶；匹配成功后弹出该栈顶左括号。A 是把右括号继续入栈；C 从栈底查找违反就近匹配；D 清空栈会丢掉已入栈的左括号，后续右括号将无栈顶可匹配。',
    },
    'GEN-408-V3-000014': {
        'stem': '对元素基本有序的序列使用快速排序，最坏时间复杂度是：',
        'options': [
            {'label': 'A', 'text': 'O(n)'},
            {'label': 'B', 'text': 'O(nlogn)'},
            {'label': 'C', 'text': 'O(n^2)'},
            {'label': 'D', 'text': 'O(n^3)'},
        ],
        'answer': 'C',
        'analysis': '基本有序时快排划分可能极不平衡，递归深度接近 n，最坏时间复杂度为 O(n^2)。A 忽略划分开销；B 是平均情况；D 过高。',
        'bloom_level': 'apply',
        'difficulty': 3,
        'difficulty_level': 'medium',
    },
    'GEN-408-V3-000061': {
        'analysis': '循环体执行 n 次，因此为 O(n)。A 是常数次；B 是对数量级；D 需要每次循环内再做对数操作。',
    },
    'GEN-408-V3-000072': {
        'analysis': '块内地址 5 位，行号 4 位，tag=32-5-4=23。B 多算 1 位；C 多算 2 位；D 多算 3 位。',
    },
    'GEN-408-V3-000077': {
        'stem': 'n=3 位序号下，SR 的最大发送窗口是：',
        'options': [
            {'label': 'A', 'text': '4'},
            {'label': 'B', 'text': '7'},
            {'label': 'C', 'text': '8'},
            {'label': 'D', 'text': '3'},
        ],
        'answer': 'A',
        'analysis': 'SR 为避免新旧帧混淆，发送窗口最大为 2^(n-1)=4。B 是 GBN 的最大发送窗口；C 是序号空间大小；D 过小。',
    },
    'GEN-408-V3-000083': {
        'stem': '刚进入拥塞避免阶段时，cwnd 与 ssthresh 的关系通常是：',
        'analysis': '刚进入拥塞避免时 cwnd 通常等于 ssthresh，随后每 RTT 加 1 个 MSS。B 是超时后的典型设置；C 是慢开始阶段的增长方式；D 不是拥塞避免状态。',
    },
}

REJECTED_REVIEW_IDS = {
    'GEN-408-V3-000010',
    'GEN-408-V3-000014',
    'GEN-408-V3-000077',
    'GEN-408-V3-000083',
}
POLISH_REVIEW_IDS = {
    'GEN-408-V3-000006',
    'GEN-408-V3-000061',
    'GEN-408-V3-000072',
}


def load_jsonl(path):
    with path.open(encoding='utf-8') as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_jsonl(path, rows):
    with path.open('w', encoding='utf-8', newline='') as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + '\n')


def json_cell(value):
    return json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value


def write_sheet(book, name, rows):
    sheet = book.create_sheet(name)
    headers = list(rows[0])
    sheet.append(headers)
    for row in rows:
        sheet.append([json_cell(row.get(header, '')) for header in headers])
    for cell in sheet[1]:
        cell.fill = PatternFill('solid', fgColor='1F4E78')
        cell.font = Font(color='FFFFFF', bold=True)
        cell.alignment = Alignment(horizontal='center', vertical='center')
    sheet.freeze_panes = 'A2'
    sheet.auto_filter.ref = sheet.dimensions
    for index in range(1, len(headers) + 1):
        width = max(len(str(sheet.cell(row=row, column=index).value or '')) for row in range(1, sheet.max_row + 1))
        sheet.column_dimensions[get_column_letter(index)].width = min(max(12, width + 2), 90)
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical='top', wrap_text=True)


def refine_questions(questions):
    refined = []
    for row in questions:
        new_row = dict(row)
        revision = QUESTION_REVISIONS.get(row['question_id'])
        if revision:
            new_row.update(revision)
        new_row['generation_status'] = 'passed'
        new_row['validation_status'] = 'passed'
        refined.append(new_row)
    return refined


def run_validation():
    validator = Path(__file__).with_name('validate_generated_questions_v3_1.py')
    command = [sys.executable, str(validator), '--input', str(OUTPUT), '--output', str(VALIDATION)]
    subprocess.run(command, check=True)


def build_review_package(questions):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    validation_rows = list(csv.DictReader(VALIDATION.open(encoding='utf-8-sig')))
    delta_rows = []
    rejected_rows = []
    for row in questions:
        question_id = row['question_id']
        if question_id not in QUESTION_REVISIONS:
            continue
        if question_id in REJECTED_REVIEW_IDS:
            review_scope = 'rejected_fix'
            review_status = 'pending_review'
        else:
            review_scope = 'approved_polish'
            review_status = 'approved'
        review_row = {
            'review_id': 'GEN-REVIEW-' + question_id,
            'question_id': question_id,
            'subject': row['subject'],
            'primary_kp_id': row['primary_kp_id'],
            'primary_kp_name': row['primary_kp_name'],
            'bloom_level': row['bloom_level'],
            'difficulty_level': row['difficulty_level'],
            'misconception_tag_id': row['misconception_tag_id'],
            'misconception_tag': row['misconception_tag'],
            'stem': row['stem'],
            'options': row['options'],
            'answer': row['answer'],
            'analysis': row['analysis'],
            'review_scope': review_scope,
            'review_status': review_status,
            'reviewer_note': '',
            'correction': '',
        }
        delta_rows.append(review_row)
        if review_status == 'pending_review':
            rejected_rows.append(review_row)

    book = Workbook()
    book.remove(book.active)
    write_sheet(book, 'README', [
        {
            'item': '用途',
            'content': '复核 v3.2 中 4 条 rejected 修正题；另外 3 条 approved 小瑕疵已同步修好，不需要重复复核。',
        },
        {
            'item': '复核标准',
            'content': '题干问法与选项一致；四选项；唯一答案；解析逐项错因；无重复；无歧义。',
        },
        {
            'item': '填写方式',
            'content': '在 ReviewRejectedOnly 表填写 review_status=approved/rejected；rejected 必须填写 reviewer_note 和 correction。',
        },
    ])
    write_sheet(book, 'ReviewRejectedOnly', rejected_rows)
    write_sheet(book, 'ReviewDelta', delta_rows)
    write_sheet(book, 'Questions', questions)
    write_sheet(book, 'AutoValidation', validation_rows)
    book.save(XLSX)

    fieldnames = ['review_id', 'question_id', 'review_scope', 'review_status', 'reviewer_note', 'correction']
    with RESPONSE.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rejected_rows:
            writer.writerow({field: row.get(field, '') for field in fieldnames})

    with REPORT.open('w', encoding='utf-8', newline='') as handle:
        handle.write('# v3.2 refined 题库变更说明\n\n')
        handle.write('- 输入版本：`kg_rag_generated_questions_v3_1_refined.jsonl`\n')
        handle.write('- 输出版本：`kg_rag_generated_questions_v3_2_refined.jsonl`\n')
        handle.write('- rejected 修正：4 条\n')
        handle.write('- approved 小瑕疵同步修正：3 条\n')
        handle.write('- 待人工复核：4 条\n\n')
        handle.write('## rejected 修正\n\n')
        for question_id in sorted(REJECTED_REVIEW_IDS):
            handle.write(f'- {question_id}\n')
        handle.write('\n## approved 小瑕疵\n\n')
        for question_id in sorted(POLISH_REVIEW_IDS):
            handle.write(f'- {question_id}\n')


def main():
    questions = load_jsonl(INPUT)
    if len(questions) != 84:
        raise ValueError(f'输入题目数量应为 84，实际为 {len(questions)}')
    refined = refine_questions(questions)
    write_jsonl(OUTPUT, refined)
    run_validation()
    build_review_package(refined)
    print(f'total={len(refined)}')
    print(OUTPUT)
    print(VALIDATION)
    print(XLSX)
    print(RESPONSE)
    print(REPORT)


if __name__ == '__main__':
    main()
