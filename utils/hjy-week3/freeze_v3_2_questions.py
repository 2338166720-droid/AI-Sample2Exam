import csv
import hashlib
import json
from collections import Counter
from datetime import date
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
GEN = ROOT / 'data' / 'generated' / '408'
INPUT = GEN / 'kg_rag_generated_questions_v3_2_refined.jsonl'
INPUT_VALIDATION = GEN / 'kg_rag_generated_questions_v3_2_refined_validation.csv'
FROZEN_DIR = ROOT / 'data' / 'frozen' / '408' / 'generated_questions'
OUTPUT = FROZEN_DIR / 'kg_rag_generated_questions_v3_2_frozen.jsonl'
OUTPUT_CSV = FROZEN_DIR / 'kg_rag_generated_questions_v3_2_frozen.csv'
OUTPUT_VALIDATION = FROZEN_DIR / 'kg_rag_generated_questions_v3_2_frozen_validation.csv'
MANIFEST = FROZEN_DIR / 'kg_rag_generated_questions_v3_2_freeze_manifest.csv'
NOTE = FROZEN_DIR / 'kg_rag_generated_questions_v3_2_freeze_note.md'


def load_jsonl(path):
    with path.open(encoding='utf-8') as handle:
        return [json.loads(line) for line in handle if line.strip()]


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def write_jsonl(path, rows):
    with path.open('w', encoding='utf-8', newline='') as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + '\n')


def write_csv(path, rows, fieldnames):
    with path.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)


def main():
    questions = load_jsonl(INPUT)
    validation = list(csv.DictReader(INPUT_VALIDATION.open(encoding='utf-8-sig')))
    if len(questions) != 84:
        raise ValueError(f'题目数量应为 84，实际为 {len(questions)}')
    if len(validation) != 84:
        raise ValueError(f'校验行数应为 84，实际为 {len(validation)}')
    if any(row['validation_status'] != 'passed' for row in validation):
        raise ValueError('存在未通过的自动校验记录')
    if any(row['validation_status'] != 'passed' or row['generation_status'] != 'passed' for row in questions):
        raise ValueError('题目状态包含未通过记录')

    FROZEN_DIR.mkdir(parents=True, exist_ok=True)
    write_jsonl(OUTPUT, questions)

    fieldnames = [
        'question_id', 'subject', 'question_type', 'stem', 'options', 'answer', 'analysis',
        'primary_kp_id', 'primary_kp_name', 'bloom_level', 'difficulty', 'difficulty_level',
        'misconception_tag_id', 'misconception_tag', 'generation_status', 'validation_status',
        'source_type', 'request_id',
    ]
    write_csv(OUTPUT_CSV, questions, fieldnames)
    validation_fields = list(validation[0])
    write_csv(OUTPUT_VALIDATION, validation, validation_fields)

    manifest_rows = []
    for path, artifact_type, rows in [
        (OUTPUT, 'program_data', len(questions)),
        (OUTPUT_CSV, 'human_readable_data', len(questions)),
        (OUTPUT_VALIDATION, 'validation_report', len(validation)),
    ]:
        manifest_rows.append({
            'file': path.name,
            'artifact_type': artifact_type,
            'sha256': sha256(path),
            'size_bytes': path.stat().st_size,
            'rows': rows,
        })
    write_csv(MANIFEST, manifest_rows, ['file', 'artifact_type', 'sha256', 'size_bytes', 'rows'])

    subject_counts = Counter(row['subject'] for row in questions)
    difficulty_counts = Counter(row['difficulty_level'] for row in questions)
    kp_counts = Counter(row['primary_kp_id'] for row in questions)
    with NOTE.open('w', encoding='utf-8', newline='') as handle:
        handle.write('# 408 生成题库 v3.2 冻结说明\n\n')
        handle.write(f'- 冻结日期：{date.today().isoformat()}\n')
        handle.write('- 来源：`data/generated/408/kg_rag_generated_questions_v3_2_refined.jsonl`\n')
        handle.write('- 状态：人工复核通过，自动校验全部通过\n')
        handle.write('- 题目数量：84\n')
        handle.write('- 覆盖知识点：12 个\n')
        handle.write('- 每个知识点题目数：7\n\n')
        handle.write('## 学科分布\n\n')
        for subject, count in sorted(subject_counts.items()):
            handle.write(f'- {subject}: {count}\n')
        handle.write('\n## 难度分布\n\n')
        for difficulty, count in sorted(difficulty_counts.items()):
            handle.write(f'- {difficulty}: {count}\n')
        handle.write('\n## 知识点分布\n\n')
        for kp_id, count in sorted(kp_counts.items()):
            handle.write(f'- {kp_id}: {count}\n')
        handle.write('\n## 使用约束\n\n')
        handle.write('1. 本目录内文件为冻结版，后续不要再直接修改。\n')
        handle.write('2. 若继续修复或扩展，请新建更高版本，例如 v3.3。\n')
        handle.write('3. 程序读取请使用 JSONL，人工查看请使用 CSV。\n')
        handle.write('4. 文件完整性以 `kg_rag_generated_questions_v3_2_freeze_manifest.csv` 为准。\n')

    print(f'questions={len(questions)}')
    print(OUTPUT)
    print(OUTPUT_CSV)
    print(OUTPUT_VALIDATION)
    print(MANIFEST)
    print(NOTE)


if __name__ == '__main__':
    main()
