import csv, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GEN = ROOT / 'data' / 'generated' / '408'
SRC = GEN / 'kg_rag_prompt_packs_v3_1.jsonl'
OUT_JSONL = GEN / 'kg_rag_llm_requests_v3_1.jsonl'
OUT_CSV = GEN / 'kg_rag_llm_requests_v3_1.csv'


def load_jsonl(path):
    with path.open(encoding='utf-8') as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8', newline='\n') as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + '\n')


def main():
    packs = [row for row in load_jsonl(SRC) if row.get('ready_for_generation')]
    rows = []
    csv_rows = []
    for pack in packs:
        rows.append({
            'request_id': pack['request_id'],
            'target_kp_id': pack['target_kp_ids'][0],
            'target_kp_name': pack['target_kp_names'][0],
            'question_type': pack['question_type'],
            'count': pack['count'],
            'system': pack['prompt']['system'],
            'user': pack['prompt']['user'],
            'expected_output_schema': pack['expected_output_schema']
        })
        csv_rows.append({
            'request_id': pack['request_id'],
            'target_kp_id': pack['target_kp_ids'][0],
            'target_kp_name': pack['target_kp_names'][0],
            'question_type': pack['question_type'],
            'count': pack['count'],
            'status': 'ready_for_llm'
        })
    write_jsonl(OUT_JSONL, rows)
    with OUT_CSV.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(csv_rows[0].keys()))
        writer.writeheader()
        writer.writerows(csv_rows)
    print(f'llm_requests={len(rows)}')
    print(f'planned_questions={sum(row['count'] for row in rows)}')
    print(OUT_JSONL)
    print(OUT_CSV)


if __name__ == '__main__':
    main()
