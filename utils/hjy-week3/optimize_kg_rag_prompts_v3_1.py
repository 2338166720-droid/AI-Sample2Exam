import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GEN = ROOT / 'data' / 'generated' / '408'
SRC = GEN / 'kg_rag_prompt_packs_v3.jsonl'
OUT = GEN / 'kg_rag_prompt_packs_v3_1.jsonl'


def load_jsonl(path):
    with path.open(encoding='utf-8') as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8', newline='\n') as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + '\n')


def compact_example(example, pack):
    tag_id = example.get('misconception_tag_id') or (pack['misconception_tag_ids'][0] if pack['misconception_tag_ids'] else '')
    tag_name = example.get('misconception_tag') or (pack['misconception_tags'][0]['tag_name'] if pack['misconception_tags'] else '')
    explanation = example.get('explanation_text', '')
    explanation = ''.join(
        ch for ch in explanation
        if not (0x1F000 <= ord(ch) <= 0x1FAFF or 0x2600 <= ord(ch) <= 0x27BF or ord(ch) == 0xFE0F)
    )
    return {
        'question_id': example['question_id'],
        'stem_text': example['stem_text'],
        'options': example['options'],
        'answer': example['answer'],
        'explanation_text': explanation,
        'bloom_level': example.get('bloom_level') or pack['bloom_level'],
        'difficulty_level': example.get('difficulty_level') or 'medium',
        'misconception_tag_id': tag_id,
        'misconception_tag': tag_name
    }


def build_user_prompt(pack, examples):
    parts = [
        'Generate questions with the following information.',
        'subject={}'.format(pack['subject']),
        'target_kp={}'.format(pack['target_kp_names'][0]),
        'prerequisites={}'.format(pack['prerequisite_kp_names']),
        'bloom={}'.format(pack['bloom_level']),
        'question_type=single_choice',
        'count={}'.format(pack['count']),
        'misconception_tags=' + json.dumps(pack['misconception_tags'], ensure_ascii=False),
        'reference_questions=' + json.dumps(examples, ensure_ascii=False),
        'Output valid JSON only.'
    ]
    return '\n'.join(parts)


def main():
    packs = load_jsonl(SRC)
    for pack in packs:
        pack['prompt_version'] = 'v3.1'
        pack['optimization'] = 'compact_few_shot_and_metadata_fill'
        pack['source_pack_request_id'] = pack['request_id']
        pack['review_status'] = 'approved'
        pack['retrieved_examples'] = [compact_example(row, pack) for row in pack['retrieved_examples']]
        pack['prompt']['user'] = build_user_prompt(pack, pack['retrieved_examples'])
    write_jsonl(OUT, packs)
    print(f'optimized_prompt_packs={len(packs)}')
    print(OUT)


if __name__ == '__main__':
    main()
