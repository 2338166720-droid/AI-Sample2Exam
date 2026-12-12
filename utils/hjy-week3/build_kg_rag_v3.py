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
RAG_PATH = GEN / 'kg_rag_retrieval_candidates_v3.jsonl'
PROMPT_PATH = GEN / 'kg_rag_prompt_packs_v3.jsonl'
REPORT_PATH = ROOT / 'docs' / 'integration' / 'hjy-week3' / 'kg_rag_v3_rebuild_report.md'
REVIEW_DIR = ROOT.parent / 'outputs_fixed' / 'hjy_week3' / 'prompt_review_package_v3'
XLSX_PATH = REVIEW_DIR / 'V3_Prompt_and_RAG_Review.xlsx'
RESPONSE_PATH = REVIEW_DIR / 'review_response_template.csv'

TARGETS = ['KP-001','KP-003','KP-006','KP-026','KP-029','KP-031','KP-036','KP-054','KP-057','KP-068','KP-087','KP-093','KP-098','KP-100']
SELECTED = {
    'KP-001': ['408-2014-001','408-2022-001','408-2019-001'],
    'KP-003': ['408-2024-001'],
    'KP-006': ['408-2009-002','408-2025-002','408-2024-002'],
    'KP-026': ['408-2022-011','408-2024-010','408-2025-010'],
    'KP-029': ['408-2024-012','408-2025-014','408-2023-013'],
    'KP-031': ['408-2014-014','408-2025-013','408-2024-014'],
    'KP-036': ['408-2015-015','408-2021-016','408-2020-015'],
    'KP-054': ['408-2024-028','408-2024-024','408-2021-024'],
    'KP-057': ['408-2020-032'],
    'KP-068': ['408-2025-026','408-2022-030','408-2016-026'],
    'KP-087': ['408-2014-036','408-2018-036','408-2023-035'],
    'KP-093': ['408-2021-035','408-2019-037','408-2010-037'],
    'KP-098': ['408-2024-038','408-2022-039','408-2021-038'],
    'KP-100': ['408-2022-038','408-2020-038','408-2017-039']
}
MANUAL_V3 = {'KP-068': {'408-2016-026'}, 'KP-093': {'408-2010-037'}}
FORBIDDEN = {'408-2017-007'}
BLOOM = {'记忆':'remember','理解':'understand','应用':'apply','分析':'analyze','评价':'evaluate','创造':'create'}
SCHEMA = {
    'type':'object',
    'required':['questions'],
    'properties':{
        'questions':{
            'type':'array',
            'minItems':5,
            'items':{
                'type':'object',
                'required':['question_id','subject','question_type','stem','options','answer','analysis','primary_kp_id','primary_kp_name','bloom_level','difficulty','difficulty_level','misconception_tag_id','misconception_tag','generation_status','validation_status','source_type','request_id'],
                'properties':{
                    'question_type':{'type':'string','const':'single_choice'},
                    'options':{'type':'array','minItems':4}
                }
            }
        }
    }
}
SYSTEM_PROMPT = '''你是计算机考研408出题助手。你必须根据给定知识点、认知层级、题型和误解标签生成题目。要求：1. 题目必须命中指定知识点。2. 不得偏离指定课程。3. 单选题必须有四个选项。4. 只能有一个正确答案。5. 干扰项必须符合指定误解标签。6. 解析必须解释正确答案为什么正确。7. 解析必须说明每个干扰项为什么错误。8. 输出必须是合法 JSON。'''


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
        target, request_id = kp_map[target_id], f'REQ-20261205-V3-{target_id}'
        qids = SELECTED[target_id]
        for rank, qid in enumerate(qids, 1):
            row = q_map[qid]
            if row['id'] in FORBIDDEN or image_risk(row) or primary_kp(row)[0] != target_id or row.get('question_type') != '单选题':
                raise ValueError(f'题目不合规：{qid}')
            source = 'manual_replacement_v3' if qid in MANUAL_V3.get(target_id,set()) else 'human_approved_v2'
            kp_id, kp_name = primary_kp(row)
            candidate = {
                'candidate_id': f'RAG3-{target_id}-{rank:03d}',
                'request_id': request_id,
                'target_kp_id': target_id,
                'target_kp_name': target['name'],
                'question_id': row['id'],
                'rank': rank,
                'score': 100 if source == 'human_approved_v2' else 80,
                'score_reason': [source],
                'selection_source': source,
                'subject': row['subject'],
                'year': row['year'],
                'question_type': row['question_type'],
                'primary_kp_id': kp_id,
                'primary_kp_name': kp_name,
                'bloom_level': row.get('bloom_level',''),
                'difficulty_level': row.get('difficulty_level',''),
                'misconception_tag_id': row.get('misconception_tag_id',''),
                'misconception_tag': row.get('misconception_tag',''),
                'stem_text': row['stem_text'],
                'options': row['options'],
                'answer': row['answer'],
                'explanation_text': row['explanation_text'],
                'review_status': 'pending_review'
            }
            rows.append(candidate)
            selected[target_id].append(candidate)
        ready = len(qids) >= 3
        audit.append({
            'target_kp_id': target_id,
            'target_kp_name': target['name'],
            'question_ids': ', '.join(qids),
            'output_count': len(qids),
            'ready_for_generation': ready,
            'block_reason': '' if ready else 'eligible_exact_match_examples_lt_3'
        })
    return rows, selected, audit


def build_user_prompt(subject, target_name, prereq_names, bloom, tags, examples):
    return f'请基于以下信息生成题目：课程={subject}；目标知识点={target_name}；前置={prereq_names}；Bloom={bloom}；题型=single_choice；生成数量=5；误解标签={tags}；参考题={examples}；请只输出合法 JSON。'


def build_prompts(kps, tags, prereq_map, selected, audit):
    kp_map = {row['kp_id']: row for row in kps}
    tag_map = {row['kp_id']: row for row in tags}
    audit_map = {row['target_kp_id']: row for row in audit}
    packs = []
    for target_id in TARGETS:
        target = kp_map[target_id]
        audit_row = audit_map[target_id]
        prereq_ids = prereq_map.get(target_id, [])
        prereq_names = [kp_map[item]['name'] for item in prereq_ids]
        tag = tag_map.get(target_id)
        misconception_tags = [tag] if tag else []
        bloom = BLOOM.get(target['bloom_level'], 'understand')
        request_id = f'REQ-20261205-V3-{target_id}'
        packs.append({
            'request_id': request_id, 'subject': target['subject'],
            'target_kp_ids': [target_id], 'target_kp_names': [target['name']],
            'prerequisite_kp_ids': prereq_ids, 'prerequisite_kp_names': prereq_names,
            'bloom_level': bloom, 'question_type': 'single_choice', 'count': 5,
            'misconception_tag_ids': [row['tag_id'] for row in misconception_tags],
            'misconception_tags': misconception_tags,
            'retrieved_examples': selected[target_id],
            'retrieved_example_count': len(selected[target_id]),
            'ready_for_generation': audit_row['ready_for_generation'],
            'block_reason': audit_row['block_reason'],
            'prompt': {'system': SYSTEM_PROMPT, 'user': build_user_prompt(target['subject'], target['name'], prereq_names, bloom, misconception_tags, selected[target_id])},
            'expected_output_schema': SCHEMA,
            'generation_status': 'ready' if audit_row['ready_for_generation'] else 'blocked_insufficient_exact_examples',
            'review_status': 'pending_review'
        })
    return packs


def review_rows(kps, audit):
    kp_map = {row['kp_id']: row for row in kps}
    audit_map = {row['target_kp_id']: row for row in audit}
    rows = []
    for target_id in TARGETS:
        kp = kp_map[target_id]
        audit_row = audit_map[target_id]
        name = kp['name']
        qids = audit_row['question_ids']
        ready = audit_row['ready_for_generation']
        rows.append({
            'review_id': f'RAG-REVIEW-V3-{target_id}',
            'review_type': 'RAG检索v3',
            'priority': 'P0',
            'file': str(RAG_PATH),
            'object_id': target_id,
            'review_content': f'{name} 的 v3 few-shot 是否适合正式出题。',
            'context_for_llm': qids,
            'llm_action': '检查主知识点精确命中、无图、解析完整和数量。',
            'standard': 'primary_kp_id=目标知识点；无图；不含408-2017-007；单选题；解析完整；数量不足必须blocked。',
            'status': 'pending_review',
            'reviewer_note': '',
            'correction': ''
        })
        rows.append({
            'review_id': f'PROMPT-REVIEW-V3-{target_id}',
            'review_type': 'Prompt包v3',
            'priority': 'P0',
            'file': str(PROMPT_PATH),
            'object_id': f'REQ-20261205-V3-{target_id}',
            'review_content': f'{name} 的 v3 Prompt 包是否可直接交给出题 Agent。',
            'context_for_llm': f'examples={qids}; ready={ready}',
            'llm_action': '检查system硬约束、user题型与数量、schema minItems/const、前置知识点和retrieved_examples一致性。',
            'standard': 'system含四条硬约束；user含题型与数量；schema含minItems=5和question_type const；前置只含直接前置；retrieved_examples与RAG一致。',
            'status': 'pending_review',
            'reviewer_note': '',
            'correction': ''
        })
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
    write_sheet(book, 'README', [{'item':'用途','content':'复核 KG-RAG v3 与 14 个 Prompt 包。'}, {'item':'重要变更','content':'Prompt补回硬约束；schema加minItems和question_type const；修正KP-068/KP-093；KP-003/KP-057数量不足时blocked。'}])
    write_sheet(book, 'P0_Review', review_rows)
    write_sheet(book, 'RAG_Top3', candidates)
    write_sheet(book, 'Prompt_Packs', packs)
    write_sheet(book, 'Replacement_Audit', audit)
    book.save(XLSX_PATH)
    with RESPONSE_PATH.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=['review_id','review_status','reviewer_note','correction'])
        writer.writeheader()
        writer.writerows({'review_id': row['review_id'], 'review_status': '', 'reviewer_note': '', 'correction': ''} for row in review_rows)


def write_report(candidates, packs, audit):
    ready = sum(row['ready_for_generation'] for row in audit)
    blocked = len(audit) - ready
    text = f'''# KG-RAG 重建报告 v3

生成日期：{date.today().isoformat()}

## 变更

1. Prompt system 补回四条硬约束。
2. Prompt user 显式写入题型与生成数量。
3. Schema 增加 minItems=5 和 question_type const。
4. KP-068 和 KP-093 替换不合格 few-shot。
5. KP-003 和 KP-057 因精确命中题不足，标记为 blocked，不强行凑数。
6. 所有 v3 产物均为 pending_review。

## 结果

| 项目 | 数量 |
|---|---:|
| RAG v3 候选 | {len(candidates)} |
| Prompt v3 包 | {len(packs)} |
| ready 知识点 | {ready} |
| blocked 知识点 | {blocked} |
'''
    REPORT_PATH.write_text(text, encoding='utf-8')


def validate(candidates, packs, prereq_map):
    candidate_map = {row['candidate_id']: row for row in candidates}
    assert len(candidate_map) == len(candidates)
    for row in candidates:
        assert row['question_id'] not in FORBIDDEN
        assert row['primary_kp_id'] == row['target_kp_id']
        assert row['question_type'] == '单选题'
        assert row['review_status'] == 'pending_review'
    for pack in packs:
        target_id = pack['target_kp_ids'][0]
        assert pack['prerequisite_kp_ids'] == prereq_map.get(target_id, [])
        assert pack['question_type'] == 'single_choice'
        assert pack['expected_output_schema']['properties']['questions']['minItems'] == 5
        assert pack['expected_output_schema']['properties']['questions']['items']['properties']['question_type']['const'] == 'single_choice'
        assert pack['review_status'] == 'pending_review'
        assert [row['candidate_id'] for row in pack['retrieved_examples']] == [candidate_map[row['candidate_id']]['candidate_id'] for row in pack['retrieved_examples']]


def main():
    kps, tags, questions = load_jsonl(KP_PATH), load_jsonl(TAG_PATH), load_jsonl(Q_PATH)
    prereq_map = direct_prereqs()
    candidates, selected, audit = build_candidates(questions, kps)
    packs = build_prompts(kps, tags, prereq_map, selected, audit)
    validate(candidates, packs, prereq_map)
    write_jsonl(RAG_PATH, candidates)
    write_jsonl(PROMPT_PATH, packs)
    rows = review_rows(kps, audit)
    write_excel(rows, candidates, packs, audit)
    write_report(candidates, packs, audit)
    print(f'rag_candidates_v3={len(candidates)}')
    print(f'prompt_packs_v3={len(packs)}')
    print(f'ready_targets={sum(row['ready_for_generation'] for row in audit)}')
    print(f'blocked_targets={sum(not row['ready_for_generation'] for row in audit)}')
    print(RAG_PATH)
    print(PROMPT_PATH)
    print(XLSX_PATH)
    print(RESPONSE_PATH)
    print(REPORT_PATH)


if __name__ == '__main__':
    main()
