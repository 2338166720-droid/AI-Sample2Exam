import argparse, csv, json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GEN = ROOT / 'data' / 'generated' / '408'
REQUEST_PATH = GEN / 'kg_rag_llm_requests_v3_1.jsonl'
REQUIRED = ['question_id','subject','question_type','stem','options','answer','analysis','primary_kp_id','primary_kp_name','bloom_level','difficulty','difficulty_level','misconception_tag_id','misconception_tag','generation_status','validation_status','source_type','request_id']


def load_jsonl(path):
    with path.open(encoding='utf-8') as handle:
        return [json.loads(line) for line in handle if line.strip()]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', default=str(GEN / 'kg_rag_generated_questions_v3_1_draft.jsonl'))
    parser.add_argument('--output', default=str(GEN / 'kg_rag_generated_questions_v3_1_validation.csv'))
    args = parser.parse_args()
    input_path = Path(args.input)
    output_path = Path(args.output)
    requests = {row['request_id']: row for row in load_jsonl(REQUEST_PATH)}
    rows = load_jsonl(input_path) if input_path.exists() else []
    seen = set()
    results = []
    grouped = defaultdict(int)
    for index, row in enumerate(rows, 1):
        errors = []
        request_id = row.get('request_id', '')
        grouped[request_id] += 1
        for field in REQUIRED:
            if field not in row:
                errors.append('missing_field:' + field)
        if row.get('question_type') != 'single_choice':
            errors.append('question_type_not_single_choice')
        options = row.get('options', [])
        if len(options) != 4:
            errors.append('options_count_not_4')
        labels = [item.get('label') for item in options]
        if row.get('answer') not in labels:
            errors.append('answer_not_in_options')
        if request_id not in requests:
            errors.append('unknown_request_id')
        else:
            if row.get('primary_kp_id') != requests[request_id]['target_kp_id']:
                errors.append('primary_kp_mismatch')
        if row.get('question_id') in seen:
            errors.append('duplicate_question_id')
        seen.add(row.get('question_id'))
        results.append({
            'row': index,
            'question_id': row.get('question_id', ''),
            'request_id': request_id,
            'primary_kp_id': row.get('primary_kp_id', ''),
            'validation_status': 'rejected' if errors else 'passed',
            'errors': ';'.join(errors)
        })
    with output_path.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=['row','question_id','request_id','primary_kp_id','validation_status','errors'])
        writer.writeheader()
        writer.writerows(results)
    passed = sum(row['validation_status'] == 'passed' for row in results)
    print(f'input={input_path}')
    print(f'total={len(results)}')
    print(f'passed={passed}')
    print(f'rejected={len(results)-passed}')
    print(f'per_request={dict(grouped)}')
    print(output_path)


if __name__ == '__main__':
    main()
