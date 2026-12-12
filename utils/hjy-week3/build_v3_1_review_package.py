import csv, json
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[2]
GEN = ROOT / 'data' / 'generated' / '408'
QUESTIONS = GEN / 'kg_rag_generated_questions_v3_1_draft.jsonl'
VALIDATION = GEN / 'kg_rag_generated_questions_v3_1_validation.csv'
OUT_DIR = ROOT.parent / 'outputs_fixed' / 'hjy_week3' / 'generated_questions_review_package_v3_1'
XLSX = OUT_DIR / '生成题人工复核清单_v3_1.xlsx'
RESPONSE = OUT_DIR / 'review_response_template.csv'


def load_jsonl(path):
    with path.open(encoding='utf-8') as handle:
        return [json.loads(line) for line in handle if line.strip()]


def json_cell(value):
    return json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value


def write_sheet(book, name, rows):
    sheet = book.create_sheet(name)
    if not rows:
        sheet['A1'] = '无数据'
        return
    headers = list(rows[0])
    sheet.append(headers)
    for row in rows:
        sheet.append([json_cell(row.get(h, '')) for h in headers])
    for cell in sheet[1]:
        cell.fill = PatternFill('solid', fgColor='1F4E78')
        cell.font = Font(color='FFFFFF', bold=True)
        cell.alignment = Alignment(horizontal='center', vertical='center')
    sheet.freeze_panes = 'A2'
    sheet.auto_filter.ref = sheet.dimensions
    for idx in range(1, len(headers) + 1):
        width = max(len(str(sheet.cell(row=row, column=idx).value or '')) for row in range(1, sheet.max_row + 1))
        sheet.column_dimensions[get_column_letter(idx)].width = min(max(12, width + 2), 90)
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical='top', wrap_text=True)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    questions = load_jsonl(QUESTIONS)
    validation = {row['question_id']: row for row in csv.DictReader(VALIDATION.open(encoding='utf-8-sig'))}
    review_rows = []
    for row in questions:
        val = validation.get(row['question_id'], {})
        review_rows.append({
            'review_id': 'GEN-REVIEW-' + row['question_id'],
            'question_id': row['question_id'],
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
            'auto_validation': val.get('validation_status', ''),
            'review_status': 'pending_review',
            'reviewer_note': '',
            'correction': ''
        })
    book = Workbook()
    book.remove(book.active)
    write_sheet(book, 'README', [
        {'item': '用途', 'content': '复核 60 道生成题的知识点、答案、解析、干扰项与误解标签。'},
        {'item': '复核标准', 'content': '知识点命中；四选项；唯一答案；解析可推导；干扰项符合误解标签；无图；无重复；题干无歧义。'},
        {'item': '填写方式', 'content': '在 Review 表填 review_status：approved/rejected；rejected 必须写 reviewer_note 和 correction。'}
    ])
    write_sheet(book, 'Review', review_rows)
    write_sheet(book, 'Questions', questions)
    write_sheet(book, 'AutoValidation', list(csv.DictReader(VALIDATION.open(encoding='utf-8-sig'))))
    book.save(XLSX)
    with RESPONSE.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=['review_id', 'review_status', 'reviewer_note', 'correction'])
        writer.writeheader()
        for row in review_rows:
            writer.writerow({'review_id': row['review_id'], 'review_status': '', 'reviewer_note': '', 'correction': ''})
    print('review_rows=' + str(len(review_rows)))
    print(XLSX)
    print(RESPONSE)


if __name__ == '__main__':
    main()
