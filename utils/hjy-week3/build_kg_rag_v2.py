import csv, json
from collections import defaultdict
from datetime import date
from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'data'
GEN = DATA / 'generated' / '408'
KP_PATH = DATA / 'frozen' / '408' / '408_knowledge_points_final_v1_locked.jsonl'
TAG_PATH = DATA / 'frozen' / '408' / 'misconception_tags' / 'misconception_tags_v2.jsonl'
Q_PATH = DATA / 'frozen' / '408' / '408_questions_v2_4_1.jsonl'
EDGE_PATH = DATA / 'frozen' / '408' / 'kg' / '408_kg_edges_v1.csv'
RAG_PATH = GEN / 'kg_rag_retrieval_candidates_v2.jsonl'
PROMPT_PATH = GEN / 'kg_rag_prompt_packs_v2.jsonl'
REPORT_PATH = ROOT / 'docs' / 'integration' / 'hjy-week3' / 'kg_rag_v2_rebuild_report.md'
REVIEW_DIR = ROOT.parent / 'outputs_fixed' / 'hjy_week3' / 'prompt_review_package_v2'
XLSX_PATH = REVIEW_DIR / '第二轮Prompt包与检索结果复核清单.xlsx'
RESPONSE_PATH = REVIEW_DIR / 'review_response_template.csv'
TARGETS = ['KP-001','KP-003','KP-006','KP-026','KP-029','KP-031','KP-036','KP-054','KP-057','KP-068','KP-087','KP-093','KP-098','KP-100']
APPROVED = {
    'KP-001': ['408-2014-001'], 'KP-003': ['408-2024-001'], 'KP-006': ['408-2009-002'],
    'KP-026': ['408-2022-011','408-2024-010'], 'KP-029': ['408-2024-012'],
    'KP-031': ['408-2014-014'], 'KP-036': ['408-2015-015'], 'KP-054': ['408-2024-028'],
    'KP-057': ['408-2010-027','408-2014-031'], 'KP-068': ['408-2025-026'],
    'KP-087': ['408-2014-036','408-2018-036','408-2023-035'], 'KP-093': ['408-2021-035'],
    'KP-098': ['408-2024-038'], 'KP-100': ['408-2022-038']
}
FORBIDDEN = {'408-2017-007'}
BLOOM = {'记忆':'remember','理解':'understand','应用':'apply','分析':'analyze','评价':'evaluate','创造':'create'}
SCHEMA = {'type':'object','required':['questions'],'properties':{'questions':{'type':'array','items':{'type':'object','required':['question_id','subject','question_type','stem','options','answer','analysis','primary_kp_id','primary_kp_name','bloom_level','difficulty','difficulty_level','misconception_tag_id','misconception_tag','generation_status','validation_status','source_type','request_id']}}}}


def load_jsonl(path):
    with path.open(encoding='utf-8') as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8', newline='\n') as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + '\n')


def primary_kp(row):
    points = row.get('knowledge_points') or []
    return (points[0]['kp_id'], points[0]['kp_name']) if points else ('', '')


def image_risk(row):
    html = (row.get('stem_html','') + row.get('explanation_html','')).lower()
    return bool(row.get('images') or '<img' in html or '<svg' in html or 'inline_svg_saved' in row.get('cleaning_flags',[]))


def direct_prereqs():
    result = defaultdict(list)
    with EDGE_PATH.open(encoding='utf-8-sig', newline='') as handle:
        for row in csv.DictReader(handle):
            if row['relation'] == 'prerequisite':
                result[row['target_kp_id']].append(row['source_kp_id'])
    return dict(result)


def build_candidates(questions, kps):
    kp_map = {row['kp_id']: row for row in kps}
    q_map = {row['id']: row for row in questions}
    rows, selected, audit = [], defaultdict(list), []
    for target_id in TARGETS:
        target, request_id = kp_map[target_id], f'REQ-20261204-V2-{target_id}'
        approved_ids = APPROVED[target_id]
        approved_rows = [q_map[qid] for qid in approved_ids]
        for row in approved_rows:
            if image_risk(row):
                raise ValueError(f'人工 approved 题目不合规：{row['id']}')
        replacement_rows = []
        for row in questions:
            if row['id'] in FORBIDDEN or row['id'] in approved_ids:
                continue
            if primary_kp(row)[0] != target_id or row.get('question_type') != '单选题':
                continue
            if int(row.get('year', 0)) > 2025 or image_risk(row):
                continue
            replacement_rows.append(row)
        replacement_rows.sort(key=lambda row: (-int(row['year']), row.get('question_number', 0), row['id']))
        chosen = (approved_rows + replacement_rows)[:3]
        for rank, row in enumerate(chosen, 1):
            source = 'human_approved_v1' if row['id'] in approved_ids else 'auto_replacement_v2'
            kp_id, kp_name = primary_kp(row)
            candidate = {
                'candidate_id': f'RAG-{target_id}-{rank:03d}', 'request_id': request_id,
                'target_kp_id': target_id, 'target_kp_name': target['name'], 'question_id': row['id'],
                'rank': rank, 'score': 100 if source == 'human_approved_v1' else 50,
                'score_reason': ['human_approved_v1'] if source == 'human_approved_v1' else ['exact_primary_kp_match'],
                'replacement_source': source, 'subject': row['subject'], 'year': row['year'],
                'question_type': row['question_type'], 'primary_kp_id': kp_id, 'primary_kp_name': kp_name,
                'bloom_level': row.get('bloom_level', ''), 'difficulty_level': row.get('difficulty_level', ''),
                'misconception_tag_id': row.get('misconception_tag_id', ''), 'misconception_tag': row.get('misconception_tag', ''),
                'stem_text': row['stem_text'], 'options': row['options'], 'answer': row['answer'],
                'explanation_text': row['explanation_text'], 'review_status': 'pending_review'
            }
            rows.append(candidate)
            selected[target_id].append(candidate)
        audit.append({
            'target_kp_id': target_id, 'target_kp_name': target['name'],
            'human_approved_count': len(approved_rows), 'eligible_replacement_count': len(replacement_rows),
            'output_count': len(chosen), 'question_ids': ', '.join(row['id'] for row in chosen)
        })
    return rows, selected, audit


def build_user_prompt(subject, target_name, prereq_names, bloom, tags, examples):
    return f'请基于以下信息生成题目：课程={subject}；目标知识点={target_name}；前置={prereq_names}；Bloom={bloom}；误解标签={tags}；参考题={examples}；请只输出合法 JSON。'


def build_prompts(kps, tags, prereq_map, selected):
    kp_map = {row['kp_id']: row for row in kps}
    tag_map = {row['kp_id']: row for row in tags}
    packs = []
    for target_id in TARGETS:
        target = kp_map[target_id]
        prereq_ids = prereq_map.get(target_id, [])
        prereq_names = [kp_map[item]['name'] for item in prereq_ids]
        tag = tag_map.get(target_id)
        misconception_tags = [tag] if tag else []
        bloom = BLOOM.get(target['bloom_level'], 'understand')
        request_id = f'REQ-20261204-V2-{target_id}'
        packs.append({
            'request_id': request_id, 'subject': target['subject'],
            'target_kp_ids': [target_id], 'target_kp_names': [target['name']],
            'prerequisite_kp_ids': prereq_ids, 'prerequisite_kp_names': prereq_names,
            'bloom_level': bloom, 'question_type': 'single_choice', 'count': 5,
            'misconception_tag_ids': [row['tag_id'] for row in misconception_tags],
            'misconception_tags': misconception_tags, 'retrieved_examples': selected[target_id],
            'prompt': {'system': '你是计算机考研408出题助手，必须按给定知识点、Bloom、题型和误解标签出题，只输出合法 JSON。', 'user': build_user_prompt(target['subject'], target['name'], prereq_names, bloom, misconception_tags, selected[target_id])},
            'expected_output_schema': SCHEMA, 'generation_status': 'not_generated', 'review_status': 'pending_review'
        })
    return packs


def review_rows(kps, tags, prereq_map, audit):
    kp_map, tag_map = {row['kp_id']: row for row in kps}, {row['kp_id']: row for row in tags}
    rows = []
    for target_id in TARGETS:
        kp = kp_map[target_id]
        audit_row = next(row for row in audit if row['target_kp_id'] == target_id)
        tag = tag_map.get(target_id)
        rows.extend([
            {'review_id': f'RAG-REVIEW-V2-{target_id}', 'review_type': 'RAG检索v2', 'priority': 'P0', 'file': str(RAG_PATH), 'object_id': target_id,
             'review_content': f'{kp['name']} 的 v2 few-shot 是否适合正式出题。', 'context_for_llm': audit_row['question_ids'],
             'llm_action': '检查主知识点精确命中、无图片风险、答案解析完整。', 'standard': 'primary_kp_id=目标知识点；无图；不含408-2017-007；单选题；解析完整。', 'status': 'pending_review', 'reviewer_note': '', 'correction': ''},
            {'review_id': f'PROMPT-REVIEW-V2-{target_id}', 'review_type': 'Prompt包v2', 'priority': 'P0', 'file': str(PROMPT_PATH), 'object_id': f'REQ-20261204-V2-{target_id}',
             'review_content': f'{kp['name']} 的 v2 Prompt 包是否可交给出题 Agent。', 'context_for_llm': f'direct_prereq={','.join(prereq_map.get(target_id, []))}; tag={tag['tag_id'] if tag else ''}; examples={audit_row['question_ids']}',
             'llm_action': '检查目标知识点、直接前置、Bloom、误解标签、参考题和 Schema。', 'standard': '字段正确；前置只含直接前置；retrieved_examples 与 RAG v2 一致；状态为 pending_review。', 'status': 'pending_review', 'reviewer_note': '', 'correction': ''}
        ])
    return rows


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
        sheet.append([json_cell(row.get(header, '')) for header in headers])
    for cell in sheet[1]:
        cell.fill = PatternFill('solid', fgColor='1F4E78')
        cell.font = Font(color='FFFFFF', bold=True)
        cell.alignment = Alignment(horizontal='center', vertical='center')
    sheet.freeze_panes, sheet.auto_filter.ref = 'A2', sheet.dimensions
    for idx in range(1, len(headers) + 1):
        width = max(len(str(sheet.cell(row=row, column=idx).value or '')) for row in range(1, sheet.max_row + 1))
        sheet.column_dimensions[get_column_letter(idx)].width = min(max(12, width + 2), 80)
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical='top', wrap_text=True)


def write_excel(review_rows, candidates, packs, audit):
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    book = Workbook()
    book.remove(book.active)
    write_sheet(book, 'README', [
        {'item': '用途', 'content': '复核 KG-RAG v2 与 14 个 Prompt 包。'},
        {'item': '重要变更', 'content': '保留 approved 种子题；替换 rejected；剔除 408-2017-007；前置改为直接前置。'},
        {'item': '状态', 'content': '全部 pending_review。'}
    ])
    write_sheet(book, 'P0_Review', review_rows)
    write_sheet(book, 'RAG_Top3', candidates)
    write_sheet(book, 'Prompt_Packs', packs)
    write_sheet(book, 'Replacement_Audit', audit)
    book.save(XLSX_PATH)
    with RESPONSE_PATH.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=['review_id', 'review_status', 'reviewer_note', 'correction'])
        writer.writeheader()
        writer.writerows({'review_id': row['review_id'], 'review_status': '', 'reviewer_note': '', 'correction': ''} for row in review_rows)


def write_report(audit, candidate_count, pack_count, prereq_count):
    human = sum(row['human_approved_count'] for row in audit)
    auto = sum(row['output_count'] - row['human_approved_count'] for row in audit)
    text = f'''# KG-RAG 重建报告 v2

生成日期：{date.today().isoformat()}

## 变更

1. 保留人工 approved 的强相关种子题。
2. 替换 rejected 检索结果，且只使用主知识点精确命中的单选题。
3. 硬性剔除 408-2017-007。
4. Prompt 前置知识点改为直接前置。
5. 所有 v2 产物均为 pending_review。
6. 408-2010-027 在当前冻结题库中主知识点为 KP-058，与人工复核目标 KP-057 不一致；本版本按人工 approved 保留，后续需要源数据复核。

## 结果

| 项目 | 数量 |
|---|---:|
| RAG v2 候选 | {candidate_count} |
| Prompt v2 包 | {pack_count} |
| 直接前置知识点总数 | {prereq_count} |
| 人工 approved 保留数 | {human} |
| 自动替补数 | {auto} |
'''
    REPORT_PATH.write_text(text, encoding='utf-8')


def validate(candidates, packs, prereq_map):
    ids = [row['candidate_id'] for row in candidates]
    assert len(ids) == len(set(ids))
    candidate_map = {row['candidate_id']: row for row in candidates}
    for row in candidates:
        assert row['question_id'] not in FORBIDDEN and row['review_status'] == 'pending_review'
        assert row['replacement_source'] == 'human_approved_v1' or row['primary_kp_id'] == row['target_kp_id']
    for pack in packs:
        target_id = pack['target_kp_ids'][0]
        assert pack['prerequisite_kp_ids'] == prereq_map.get(target_id, []) and pack['review_status'] == 'pending_review'
        assert [row['candidate_id'] for row in pack['retrieved_examples']] == [candidate_map[item]['candidate_id'] for item in [row['candidate_id'] for row in pack['retrieved_examples']]]


def main():
    kps, tags, questions = load_jsonl(KP_PATH), load_jsonl(TAG_PATH), load_jsonl(Q_PATH)
    prereq_map = direct_prereqs()
    candidates, selected, audit = build_candidates(questions, kps)
    packs = build_prompts(kps, tags, prereq_map, selected)
    validate(candidates, packs, prereq_map)
    write_jsonl(RAG_PATH, candidates)
    write_jsonl(PROMPT_PATH, packs)
    rows = review_rows(kps, tags, prereq_map, audit)
    write_excel(rows, candidates, packs, audit)
    write_report(audit, len(candidates), len(packs), sum(len(values) for values in prereq_map.values()))
    print(f'rag_candidates_v2={len(candidates)}')
    print(f'prompt_packs_v2={len(packs)}')
    print(f'human_approved_kept={sum(row['human_approved_count'] for row in audit)}')
    print(f'auto_replacements={sum(row['output_count'] - row['human_approved_count'] for row in audit)}')
    print(RAG_PATH)
    print(PROMPT_PATH)
    print(XLSX_PATH)
    print(RESPONSE_PATH)
    print(REPORT_PATH)


if __name__ == '__main__':
    main()
