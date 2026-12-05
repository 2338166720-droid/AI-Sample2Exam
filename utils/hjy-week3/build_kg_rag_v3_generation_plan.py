import csv, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GEN = ROOT / 'data' / 'generated' / '408'
PROMPT_PATH = GEN / 'kg_rag_prompt_packs_v3.jsonl'
READY_PATH = GEN / 'kg_rag_ready_targets_v3.jsonl'
BATCH_PATH = GEN / 'kg_rag_generation_batch_plan_v3.jsonl'
CSV_PATH = GEN / 'kg_rag_ready_targets_v3.csv'


def load_jsonl(path):
    with path.open(encoding='utf-8') as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8', newline='\n') as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + '\n')


def main():
    packs = load_jsonl(PROMPT_PATH)
    ready_packs = [row for row in packs if row.get('ready_for_generation')]
    blocked_packs = [row for row in packs if not row.get('ready_for_generation')]
    write_jsonl(READY_PATH, ready_packs)
    batch_rows, csv_rows = [], []
    for pack in ready_packs:
        batch_rows.append({
            'request_id': pack['request_id'],
            'subject': pack['subject'],
            'target_kp_id': pack['target_kp_ids'][0],
            'target_kp_name': pack['target_kp_names'][0],
            'question_type': pack['question_type'],
            'count': pack['count'],
            'bloom_level': pack['bloom_level'],
            'misconception_tag_ids': pack['misconception_tag_ids'],
            'retrieved_example_count': pack['retrieved_example_count'],
            'prompt_pack': str(PROMPT_PATH)
        })
        csv_rows.append({
            'request_id': pack['request_id'],
            'subject': pack['subject'],
            'target_kp_id': pack['target_kp_ids'][0],
            'target_kp_name': pack['target_kp_names'][0],
            'question_type': pack['question_type'],
            'count': pack['count'],
            'retrieved_example_count': pack['retrieved_example_count'],
            'generation_status': pack['generation_status']
        })
    write_jsonl(BATCH_PATH, batch_rows)
    with CSV_PATH.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(csv_rows[0].keys()))
        writer.writeheader()
        writer.writerows(csv_rows)
    print(f'ready_targets={len(ready_packs)}')
    print(f'blocked_targets={len(blocked_packs)}')
    print(f'planned_questions={sum(row['count'] for row in ready_packs)}')
    print(READY_PATH)
    print(BATCH_PATH)
    print(CSV_PATH)


if __name__ == '__main__':
    main()
