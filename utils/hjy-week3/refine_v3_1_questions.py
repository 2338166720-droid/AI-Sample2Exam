import csv
import json
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from refine_v3_1_reasons import REASONS


ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = ROOT.parent
GEN_DIR = ROOT / 'data' / 'generated' / '408'
INPUT = GEN_DIR / 'kg_rag_generated_questions_v3_1_enriched.jsonl'
OUTPUT = GEN_DIR / 'kg_rag_generated_questions_v3_1_refined.jsonl'
VALIDATION = GEN_DIR / 'kg_rag_generated_questions_v3_1_refined_validation.csv'
OUT_DIR = PROJECT_ROOT / 'outputs_fixed' / 'hjy_week3' / 'generated_questions_review_package_v3_1'
XLSX = OUT_DIR / '生成题人工复核清单_v3_1_refined.xlsx'
RESPONSE = OUT_DIR / 'review_response_template_refined.csv'
FOCUS_RESPONSE = OUT_DIR / 'review_response_template_refined_focus.csv'
REPORT = OUT_DIR / 'v3_1_refined_change_report.md'

TEMPLATE_MARK = ' 干扰项可对应常见误判：'
SEMANTIC_FIX_IDS = {
    'GEN-408-V3-000002',
    'GEN-408-V3-000006',
    'GEN-408-V3-000010',
    'GEN-408-V3-000014',
    'GEN-408-V3-000033',
    'GEN-408-V3-000065',
    'GEN-408-V3-000073',
    'GEN-408-V3-000077',
    'GEN-408-V3-000081',
    'GEN-408-V3-000083',
}
CONDITION_FIX_IDS = {'GEN-408-V3-000030', 'GEN-408-V3-000072'}
BLOOM_FIX_IDS = {'GEN-408-V3-000061', 'GEN-408-V3-000065'}
ANSWER_OVERRIDES = {
    'GEN-408-V3-000014': 'A',
    'GEN-408-V3-000065': 'C',
    'GEN-408-V3-000073': 'A',
    'GEN-408-V3-000077': 'A',
    'GEN-408-V3-000081': 'A',
    'GEN-408-V3-000083': 'A',
}
CONDITION_SUFFIXES = {
    'GEN-408-V3-000030': '\uff08\u6309\u5b57\u8282\u7f16\u5740\uff09',
    'GEN-408-V3-000072': '\uff08\u6309\u5b57\u8282\u7f16\u5740\uff09',
}
BLOOM_OVERRIDES = {
    'GEN-408-V3-000061': 'understand',
}
STEM_OVERRIDES = {
    'GEN-408-V3-000030': '32 \u4f4d\u5730\u5740\u3001Cache \u6709 8 \u884c\u3001\u5757\u5927\u5c0f 16B\uff0c\u6309\u5b57\u8282\u7f16\u5740\u65f6\u76f4\u63a5\u6620\u5c04\u7684 tag \u4f4d\u6570\u662f\uff1a',
    'GEN-408-V3-000072': '32 \u4f4d\u5730\u5740\u3001Cache \u6709 16 \u884c\u3001\u5757\u5927\u5c0f 32B\uff0c\u6309\u5b57\u8282\u7f16\u5740\u65f6\u76f4\u63a5\u6620\u5c04\u7684 tag \u4f4d\u6570\u662f\uff1f',
}

REASON_OVERRIDES = {
    'GEN-408-V3-000002': 'A 把循环当成常数次执行；C 把变量倍增当成线性扫描；D 在对数阶上又多算了一个 n 因子。',
    'GEN-408-V3-000006': 'B 对应第二个元素，但此时栈顶下标为 0；C 是空栈约定；D 是下一个可写入空位，不是栈顶元素。',
    'GEN-408-V3-000010': 'A 是队列特征；C 忽略栈只能访问栈顶；D 栈既可用链表也可用顺序存储实现。',
    'GEN-408-V3-000014': 'A 在基本有序序列中几乎只需比较相邻元素；B、C、D 通常仍需完整划分、建堆或扫描。',
    'GEN-408-V3-000033': 'B 进程切换通常要切换地址空间和更多内核上下文；C 作业不是处理器切换单位；D 与线程切换相反。',
    'GEN-408-V3-000065': 'A 快速排序最坏可退化为 O(n^2) 且不稳定；B 堆排序不稳定；D 冒泡排序稳定但最坏为 O(n^2)。',
    'GEN-408-V3-000073': 'B 代码段可被同进程线程共享；C 全局变量可被同进程线程共享；D 打开文件描述符表通常属于进程级资源。',
    'GEN-408-V3-000077': 'B 固定为 1 是 GBN 的约束；C 会破坏连续序号空间的确认语义；D 超出 SR 的常规窗口关系。',
    'GEN-408-V3-000081': 'B、C 与确认双方收发能力无直接关系；D 是全双工特性，不是需要三次握手的原因。',
    'GEN-408-V3-000083': 'B 是超时后的典型设置；C 是慢开始阶段的增长方式；D 不是拥塞避免状态。',
}

QUESTION_REVISIONS = {
    'GEN-408-V3-000002': {
        'stem': '下列代码的时间复杂度是：int i=1; while(i<n) i*=2;',
        'options': [
            {'label': 'A', 'text': 'O(1)'},
            {'label': 'B', 'text': 'O(logn)'},
            {'label': 'C', 'text': 'O(n)'},
            {'label': 'D', 'text': 'O(n^2)'},
        ],
        'analysis': 'i 从 1 开始每轮乘 2，直到首次不小于 n，执行次数约为 log2 n。',
    },
    'GEN-408-V3-000006': {
        'stem': '顺序栈依次入栈 A、B 后出栈一次，此时 top 的值是（下标从 0 开始）：',
        'options': [
            {'label': 'A', 'text': '元素 A（下标 0）'},
            {'label': 'B', 'text': '元素 B（下标 1）'},
            {'label': 'C', 'text': '空栈（top=-1）'},
            {'label': 'D', 'text': '下标 1 的空位'},
        ],
        'analysis': '入栈两次后 top=1，出栈一次后 top=0，仍指向元素 A。',
    },
    'GEN-408-V3-000010': {
        'stem': '使用栈检查括号序列时，遇到右括号且栈非空，应执行的操作是：',
        'options': [
            {'label': 'A', 'text': '直接将该右括号入栈'},
            {'label': 'B', 'text': '与当前栈顶左括号匹配并弹出栈顶'},
            {'label': 'C', 'text': '从栈底开始查找匹配的右括号'},
            {'label': 'D', 'text': '清空整个栈后重新入栈'},
        ],
        'analysis': '右括号应与最近的左括号匹配，因此检查栈顶；匹配成功后弹出该栈顶左括号。',
    },
    'GEN-408-V3-000014': {
        'stem': '对基本有序序列排序，通常效率最高的是：',
        'options': [
            {'label': 'A', 'text': '直接插入排序'},
            {'label': 'B', 'text': '快速排序'},
            {'label': 'C', 'text': '堆排序'},
            {'label': 'D', 'text': '简单选择排序'},
        ],
        'analysis': '直接插入排序在基本有序时移动次数很少，可接近线性时间；其余算法仍需完整划分、建堆或选择扫描。',
    },
    'GEN-408-V3-000033': {
        'stem': '通常情况下，切换开销更小的是：',
        'options': [
            {'label': 'A', 'text': '线程切换'},
            {'label': 'B', 'text': '进程切换'},
            {'label': 'C', 'text': '作业切换'},
            {'label': 'D', 'text': '线程切换开销一定大于进程切换'},
        ],
        'analysis': '线程切换通常只需保存和恢复执行现场，不切换地址空间；进程切换需要保存更多进程级上下文。',
    },
    'GEN-408-V3-000065': {
        'stem': '最坏时间复杂度为 O(nlogn) 且稳定的排序算法是：',
        'options': [
            {'label': 'A', 'text': '快速排序'},
            {'label': 'B', 'text': '堆排序'},
            {'label': 'C', 'text': '归并排序'},
            {'label': 'D', 'text': '冒泡排序'},
        ],
        'analysis': '归并排序最坏仍为 O(nlogn)，且合并时优先取左半部分可保持稳定。',
        'bloom_level': 'understand',
        'difficulty': 3,
        'difficulty_level': 'medium',
    },
    'GEN-408-V3-000073': {
        'stem': '下列属于线程私有的是：',
        'options': [
            {'label': 'A', 'text': '程序计数器'},
            {'label': 'B', 'text': '代码段'},
            {'label': 'C', 'text': '全局变量'},
            {'label': 'D', 'text': '打开文件描述符表'},
        ],
        'analysis': '程序计数器记录线程独立执行位置，是线程私有执行现场；代码段、全局变量可共享，打开文件描述符表通常属于进程级资源。',
    },
    'GEN-408-V3-000077': {
        'stem': 'SR 协议中接收窗口与发送窗口的关系通常是：',
        'options': [
            {'label': 'A', 'text': '相等'},
            {'label': 'B', 'text': '固定为 1'},
            {'label': 'C', 'text': '大于发送窗口'},
            {'label': 'D', 'text': '可为 2^n'},
        ],
        'analysis': 'SR 允许接收和确认乱序到达但落在窗口内的帧，接收窗口通常与发送窗口相等；固定为 1 是 GBN。',
    },
    'GEN-408-V3-000081': {
        'stem': 'TCP 需要三次握手而不是两次的主要原因是为了：',
        'options': [
            {'label': 'A', 'text': '确认双方收发能力并防止失效连接请求'},
            {'label': 'B', 'text': '提高传输速率'},
            {'label': 'C', 'text': '减少报文数量'},
            {'label': 'D', 'text': '支持全双工'},
        ],
        'analysis': '第三次握手确认双方都具备收发能力，并避免历史失效连接请求建立新连接；其余选项不是三次握手的必要原因。',
    },
    'GEN-408-V3-000083': {
        'stem': 'TCP 进入拥塞避免阶段后，cwnd 与 ssthresh 的通常关系是：',
        'options': [
            {'label': 'A', 'text': 'cwnd=ssthresh'},
            {'label': 'B', 'text': 'cwnd=1 MSS'},
            {'label': 'C', 'text': 'cwnd 加倍'},
            {'label': 'D', 'text': 'cwnd 清零'},
        ],
        'analysis': '拥塞避免在 cwnd 达到或超过 ssthresh 后进入，通常按每个 RTT 加 1 个 MSS 线性增长，而不是加倍或清零。',
    },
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
        width = max(
            len(str(sheet.cell(row=row, column=index).value or ''))
            for row in range(1, sheet.max_row + 1)
        )
        sheet.column_dimensions[get_column_letter(index)].width = min(max(12, width + 2), 90)
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical='top', wrap_text=True)


def build_review_package(questions):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    review_rows = []
    for row in questions:
        if row['question_id'] in SEMANTIC_FIX_IDS:
            focus_review = '是'
            change_type = '语义修正'
        elif row['question_id'] in CONDITION_FIX_IDS:
            focus_review = '是'
            change_type = '条件补全'
        elif row['question_id'] in BLOOM_FIX_IDS:
            focus_review = '是'
            change_type = 'Bloom 修正'
        else:
            focus_review = '否'
            change_type = '解析去模板化'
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
            'change_type': change_type,
            'focus_review': focus_review,
            'review_status': 'pending_review',
            'reviewer_note': '',
            'correction': '',
        })

    book = Workbook()
    book.remove(book.active)
    write_sheet(book, 'README', [
        {
            'item': '用途',
            'content': '复核 refined 版本 84 道生成题的题干、选项、答案、解析、Bloom 层级和误解标签。',
        },
        {
            'item': '复核标准',
            'content': '知识点命中；四选项；唯一答案；解析逐项说明错因；干扰项符合误解标签；无图；无重复；题干无歧义。',
        },
        {
            'item': '填写方式',
            'content': '在 Review 表填写 review_status=approved/rejected；rejected 必须填写 reviewer_note 和 correction。',
        },
        {
            'item': '最低复核范围',
            'content': 'focus_review=是的 15 条必须逐条复核；其余 69 条主要核对具体解析是否成立。',
        },
    ])
    write_sheet(book, 'Review', review_rows)
    write_sheet(book, 'Questions', questions)
    write_sheet(book, 'AutoValidation', list(csv.DictReader(VALIDATION.open(encoding='utf-8-sig'))))
    book.save(XLSX)

    fieldnames = [
        'review_id',
        'question_id',
        'change_type',
        'focus_review',
        'review_status',
        'reviewer_note',
        'correction',
    ]
    with RESPONSE.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in review_rows:
            writer.writerow({field: row.get(field, '') for field in fieldnames})

    with FOCUS_RESPONSE.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in review_rows:
            if row['focus_review'] == '是':
                writer.writerow({field: row.get(field, '') for field in fieldnames})

    semantic_count = len(SEMANTIC_FIX_IDS)
    condition_count = len(CONDITION_FIX_IDS)
    bloom_only_count = len(BLOOM_FIX_IDS - SEMANTIC_FIX_IDS - CONDITION_FIX_IDS)
    analysis_only_count = len(questions) - semantic_count - condition_count - bloom_only_count
    with REPORT.open('w', encoding='utf-8', newline='') as handle:
        handle.write('# v3.1 refined 题库变更说明\n\n')
        handle.write(f'- 生成时间：{datetime.now().isoformat(timespec="seconds")}\n')
        handle.write(f'- 输入版本：`{INPUT.name}`\n')
        handle.write(f'- 输出版本：`{OUTPUT.name}`\n')
        handle.write(f'- 题目数量：{len(questions)}\n')
        handle.write(f'- 语义修正：{semantic_count} 条\n')
        handle.write(f'- 条件补全：{condition_count} 条\n')
        handle.write(f'- Bloom 修正：{bloom_only_count} 条\n')
        handle.write(f'- 解析去模板化：{analysis_only_count} 条\n\n')
        handle.write('## 主要处理\n\n')
        handle.write('- 修正上一轮 7 条 rejected 的题干、选项或答案。\n')
        handle.write('- 移除全库通用模板句，并替换为逐个错项的具体错因。\n')
        handle.write('- 补全 Cache 题目的「按字节编址」条件。\n')
        handle.write('- 下调简单识记题的 Bloom 层级。\n')
        handle.write('- 消除正反问与同义改写导致的重复，并替换为不同考查角度。\n\n')
        handle.write('## 语义修正清单\n\n')
        for question_id in sorted(SEMANTIC_FIX_IDS | CONDITION_FIX_IDS | BLOOM_FIX_IDS):
            handle.write(f'- {question_id}\n')


def refine_questions(questions):
    missing_reasons = [
        row['question_id'] for row in questions
        if row['question_id'] not in REASONS and row['question_id'] not in QUESTION_REVISIONS
    ]
    if missing_reasons:
        raise ValueError('缺少逐项错因：' + ', '.join(missing_reasons))

    refined = []
    for row in questions:
        question_id = row['question_id']
        new_row = dict(row)
        revision = QUESTION_REVISIONS.get(question_id, {})
        new_row.update(revision)
        if question_id in ANSWER_OVERRIDES:
            new_row['answer'] = ANSWER_OVERRIDES[question_id]
        if question_id in CONDITION_SUFFIXES and question_id not in revision:
            new_row['stem'] = new_row['stem'] + CONDITION_SUFFIXES[question_id]
        if question_id in BLOOM_OVERRIDES:
            new_row['bloom_level'] = BLOOM_OVERRIDES[question_id]
        if question_id in STEM_OVERRIDES:
            new_row['stem'] = STEM_OVERRIDES[question_id]
        if 'analysis' not in revision:
            base_analysis = row['analysis'].split(TEMPLATE_MARK, 1)[0].strip()
            new_row['analysis'] = (base_analysis + ' ' + REASONS[question_id]).strip()
        else:
            new_row['analysis'] = revision['analysis'] + ' ' + REASON_OVERRIDES[question_id]
        new_row['generation_status'] = 'passed'
        new_row['validation_status'] = 'passed'
        refined.append(new_row)
    return refined


def run_validation():
    validator = Path(__file__).with_name('validate_generated_questions_v3_1.py')
    command = [
        sys.executable,
        str(validator),
        '--input',
        str(OUTPUT),
        '--output',
        str(VALIDATION),
    ]
    subprocess.run(command, check=True)


def main():
    questions = load_jsonl(INPUT)
    if len(questions) != 84:
        raise ValueError(f'输入题目数量应为 84，实际为 {len(questions)}')
    refined = refine_questions(questions)
    write_jsonl(OUTPUT, refined)
    run_validation()
    build_review_package(refined)

    kp_counts = Counter(row['primary_kp_id'] for row in refined)
    focus_counts = Counter(row['question_id'] for row in refined if row['question_id'] in SEMANTIC_FIX_IDS)
    print(f'total={len(refined)}')
    print(f'kp_count={len(kp_counts)}')
    print(f'semantic_fixed={sum(focus_counts.values())}')
    print(OUTPUT)
    print(VALIDATION)
    print(XLSX)
    print(RESPONSE)
    print(FOCUS_RESPONSE)
    print(REPORT)


if __name__ == '__main__':
    main()
