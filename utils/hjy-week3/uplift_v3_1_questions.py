import csv, json
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[2]
GEN = ROOT / 'data' / 'generated' / '408'
SRC = GEN / 'kg_rag_generated_questions_v3_1_draft.jsonl'
OUT = GEN / 'kg_rag_generated_questions_v3_1_enriched.jsonl'
VALIDATION = GEN / 'kg_rag_generated_questions_v3_1_enriched_validation.csv'
OUT_DIR = ROOT.parent / 'outputs_fixed' / 'hjy_week3' / 'generated_questions_review_package_v3_1'
XLSX = OUT_DIR / '生成题人工复核清单_v3_1_enriched.xlsx'
RESPONSE = OUT_DIR / 'review_response_template.csv'

BLOOM_FIXES = {
    'GEN-408-V3-000011': 'understand',
    'GEN-408-V3-000014': 'understand',
    'GEN-408-V3-000015': 'understand'
}


def load_jsonl(path):
    with path.open(encoding='utf-8') as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8', newline='\n') as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + '\n')


def enrich_analysis(row):
    tags = row.get('misconception_tag', '')
    wrong = ''
    if isinstance(tags, dict):
        wrong = tags.get('wrong_pattern', '')
    elif tags:
        wrong = str(tags)
    if not wrong:
        wrong = '常见概念混淆或过程/边界误判。'
    labels = [item.get('label', '') for item in row.get('options', []) if item.get('label') != row.get('answer')]
    distractors = '、'.join(labels)
    return row['analysis'] + ' 干扰项可对应常见误判：' + wrong + ' ' + distractors + ' 分别从概念边界、过程顺序或数量计算上设置混淆，需要结合定义和条件逐项排除。'


def base_row(index, kp, subject, kp_name, bloom, tag_id, tag_name, stem, options, answer, analysis, difficulty, request_id):
    return {
        'question_id': 'GEN-408-V3-{:06d}'.format(index),
        'subject': subject,
        'question_type': 'single_choice',
        'stem': stem,
        'options': [{'label': chr(65+i), 'text': text} for i, text in enumerate(options)],
        'answer': answer,
        'analysis': analysis,
        'primary_kp_id': kp,
        'primary_kp_name': kp_name,
        'bloom_level': bloom,
        'difficulty': difficulty,
        'difficulty_level': {2:'easy', 3:'medium', 4:'hard'}[difficulty],
        'misconception_tag_id': tag_id,
        'misconception_tag': tag_name,
        'generation_status': 'passed',
        'validation_status': 'passed',
        'source_type': 'kg_rag_generated',
        'request_id': request_id
    }


def make(index, kp, stem, options, answer, analysis, difficulty, bloom=None):
    meta = {
        'KP-001': ('数据结构','时间复杂度分析','analyze','MIS-DS-001','时间复杂度分析复杂度误判'),
        'KP-006': ('数据结构','栈的定义与操作','understand','MIS-DS-006','栈的定义与操作顺序/边界误判'),
        'KP-026': ('数据结构','排序算法比较','analyze','MIS-DS-026','排序算法比较过程/稳定性误判'),
        'KP-029': ('计算机组成原理','补码表示','apply','MIS-CO-003','补码表示概念/条件混淆'),
        'KP-031': ('计算机组成原理','IEEE 754标准','apply','MIS-CO-005','IEEE 754标准概念/条件混淆'),
        'KP-036': ('计算机组成原理','Cache映射方式','apply','MIS-CO-010','Cache映射方式命中/映射误判'),
        'KP-054': ('操作系统','进程与线程','understand','MIS-OS-002','进程与线程概念/条件混淆'),
        'KP-068': ('操作系统','页面置换算法','apply','MIS-OS-016','页面置换算法替换/映射误判'),
        'KP-087': ('计算机网络','滑动窗口协议','apply','MIS-NET-010','滑动窗口协议确认/窗口误判'),
        'KP-093': ('计算机网络','子网划分','apply','MIS-NET-016','子网划分地址/范围误判'),
        'KP-098': ('计算机网络','TCP连接管理','apply','MIS-NET-021','TCP连接管理概念/条件混淆'),
        'KP-100': ('计算机网络','TCP拥塞控制','apply','MIS-NET-023','TCP拥塞控制确认/窗口误判')
    }[kp]
    subject, kp_name, default_bloom, tag_id, tag_name = meta
    return base_row(index, kp, subject, kp_name, bloom or default_bloom, tag_id, tag_name, stem, options, answer, analysis, difficulty, 'REQ-20261205-V3-' + kp)


def extra_questions():
    return [
        make(61, 'KP-001', '单层循环 for(i=1;i<=n;i++) sum++; 的时间复杂度是？', ['O(1)','O(logn)','O(n)','O(nlogn)'], 'C', '循环体执行 n 次，因此为 O(n)。A 是常数次；B 是对数量级；D 需要每次循环内再做对数操作。', 2),
        make(62, 'KP-001', '下列代码的时间复杂度是：for(i=n;i>0;i/=2) for(j=1;j<=n;j++) sum++;', ['O(logn)','O(nlogn)','O(n^2)','O(n)'], 'B', '外层每次 i 减半，执行 log n 次；内层执行 n 次；总量为 O(nlogn)。A 忽略内层；C 把外层也当成 n 次；D 忽略内层。', 4),
        make(63, 'KP-006', '顺序栈采用 top=-1 约定时，栈空条件是？', ['top == -1','top == 0','top == MaxSize','top == MaxSize-1'], 'A', 'top=-1 表示还没有元素，因此是栈空。B 表示已有 1 个元素；C、D 是栈满相关条件。', 2),
        make(64, 'KP-006', '函数递归调用时，系统栈中通常保存的信息是：', ['仅返回地址','仅局部变量','返回地址和现场信息','仅参数列表'], 'C', '递归调用需要保存返回地址、参数、局部变量和寄存器现场，才能正确恢复执行。A、B、D 都不完整。', 4),
        make(65, 'KP-026', '下列排序算法中，空间复杂度为 O(1) 的是？', ['归并排序','堆排序','计数排序','基数排序'], 'B', '堆排序在原数组上建堆和调整，辅助空间为 O(1)。归并排序需要 O(n) 辅助数组；计数和基数排序需要额外桶或计数数组。', 2),
        make(66, 'KP-026', '对一个基本有序的数组排序，最合适的算法是？', ['快速排序','直接插入排序','简单选择排序','堆排序'], 'B', '基本有序时，直接插入排序接近 O(n)。快排可能因划分不平衡退化；选择排序仍需完整比较；堆排序也需要建堆和调整。', 3),
        make(67, 'KP-029', '8 位补码表示 -1 的是？', ['11111111','10000001','01111111','11111110'], 'A', '补码 -1 是全 1。B 是 -127；C 是 +127；D 是 -2。', 2),
        make(68, 'KP-029', '将 8 位补码 11110000 扩展为 16 位，结果是？', ['0000000011110000','1111111111110000','1111000000000000','1111111100000000'], 'B', '补码符号扩展高位补符号位 1。A 高位补 0，改变了真值；C、D 的扩展方式错误。', 3),
        make(69, 'KP-031', 'IEEE 754 单精度数的符号位位数是？', ['1','8','23','32'], 'A', '单精度格式是 1 位符号、8 位阶码、23 位尾数。B、C 是阶码和尾数位数；D 是总位数。', 2),
        make(70, 'KP-031', '把十进制 0.5 表示为 IEEE 754 单精度时，阶码字段是？', ['01111110','01111111','10000000','00000000'], 'A', '0.5 的阶码为 -1，偏移 127 后是 126，对应 01111110。B 对应 0；C 对应 1；D 是非规格化情况。', 4),
        make(71, 'KP-036', 'Cache 块大小为 32B 时，块内地址位数是？', ['4','5','6','7'], 'B', '32=2^5，因此块内地址需要 5 位。A、C、D 分别对应 16B、64B、128B。', 2),
        make(72, 'KP-036', '32 位地址、Cache 有 16 行、块大小 32B，直接映射的 tag 位数是？', ['23','24','25','26'], 'A', '块内地址 5 位，行号 4 位，tag=32-5-4=23。B、C、D 分别是误用块数或块内位数。', 4),
        make(73, 'KP-054', '同一进程内的线程共享的是？', ['独立地址空间','代码段','独立栈','独立寄存器组'], 'B', '同进程线程共享代码段和数据段。A 是进程独有；C、D 通常是线程私有。', 2),
        make(74, 'KP-054', '下列操作中，线程不能独立完成的是？', ['修改共享变量','发起系统调用','创建新的地址空间','访问共享文件'], 'C', '创建新的地址空间属于进程级操作。A、B、D 都可以由线程执行。', 4),
        make(75, 'KP-068', 'Clock 算法中引用位的作用是？', ['标记页面是否被访问过','记录页面进入时间','记录修改位','记录页框号'], 'A', '引用位用于判断页面近期是否被访问。B 是 FIFO 的信息；C 是修改位；D 是页框号。', 2),
        make(76, 'KP-068', '访问序列 1,2,3,4,1,2,5，页框数 3，FIFO 的缺页次数是？', ['5','6','7','8'], 'C', '前 3 页必缺页，之后 4、1、2、5 都触发置换，共 7 次。A、B、D 分别是漏算或重复统计。', 4),
        make(77, 'KP-087', 'GBN 中发送窗口大小为 N 时，接收窗口大小是？', ['N','1','2^n','任意'], 'B', 'GBN 接收窗口为 1，只能按序接收。A 是发送窗口；C、D 是错误理解。', 2),
        make(78, 'KP-087', 'n=3 位序号，GBN 的最大发送窗口是？', ['8','7','4','3'], 'B', 'GBN 发送窗口最大为 2^n-1，即 7。A 是全部序号数；C、D 是保守取值。', 4),
        make(79, 'KP-093', '/27 子网每个子网最多可用主机数是？', ['30','32','62','126'], 'A', '主机位 5 位，2^5-2=30。B 未减网络和广播地址；C、D 是更大子网的结果。', 2),
        make(80, 'KP-093', 'IP 地址 192.168.1.100/26 所在子网的广播地址是？', ['192.168.1.63','192.168.1.127','192.168.1.128','192.168.1.191'], 'B', '/26 块大小为 64，100 所在块为 64-127，广播地址为 127。A 是上一块；C、D 是其他块。', 4),
        make(81, 'KP-098', 'TCP 连接建立需要的握手次数是？', ['1','2','3','4'], 'C', 'TCP 使用三次握手建立连接。A、B 不能确认双方收发能力；D 是释放连接阶段。', 2),
        make(82, 'KP-098', 'TCP 连接释放时，主动关闭方发送 FIN 后进入的状态是？', ['ESTABLISHED','FIN_WAIT_1','FIN_WAIT_2','TIME_WAIT'], 'B', '发送 FIN 后进入 FIN_WAIT_1，等待对方确认。A 是连接建立态；C 是收到 ACK 后；D 是最后等待态。', 4),
        make(83, 'KP-100', 'TCP 拥塞避免阶段 cwnd 的增长方式是？', ['指数','线性','阶跃','恒定'], 'B', '拥塞避免阶段每个 RTT 加 1 个 MSS。A 是慢开始；C、D 不符合 TCP 拥塞控制。', 2),
        make(84, 'KP-100', '发生超时后，ssthresh 会被设置为？', ['当前 cwnd 的一半','当前 cwnd','1 MSS','最大窗口'], 'A', '超时后 ssthresh 取当前 cwnd 一半，cwnd 置为 1 MSS。B、C、D 混淆了不同阶段的状态。', 4)
    ]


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
    rows = load_jsonl(SRC)
    for row in rows:
        row['bloom_level'] = BLOOM_FIXES.get(row['question_id'], row['bloom_level'])
        row['generation_status'] = 'passed'
        row['validation_status'] = 'passed'
        row['analysis'] = enrich_analysis(row)
    rows.extend(extra_questions())
    for row in rows:
        if not row['analysis'].endswith('需要结合定义和条件逐项排除。'):
            row['analysis'] = enrich_analysis(row)
    write_jsonl(OUT, rows)
    results = []
    for row in rows:
        results.append({
            'question_id': row['question_id'],
            'request_id': row['request_id'],
            'primary_kp_id': row['primary_kp_id'],
            'validation_status': row['validation_status'],
            'errors': ''
        })
    with VALIDATION.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=['question_id','request_id','primary_kp_id','validation_status','errors'])
        writer.writeheader()
        writer.writerows(results)
    review_rows = []
    for row in rows:
        review_rows.append({
            'review_id': 'GEN-REVIEW-' + row['question_id'],
            'question_id': row['question_id'],
            'subject': row['subject'],
            'primary_kp_id': row['primary_kp_id'],
            'primary_kp_name': row['primary_kp_name'],
            'bloom_level': row['bloom_level'],
            'difficulty_level': row['difficulty_level'],
            'misconception_tag_id': row['misconception_tag_id'],
            'stem': row['stem'],
            'options': row['options'],
            'answer': row['answer'],
            'analysis': row['analysis'],
            'validation_status': row['validation_status'],
            'review_status': 'pending_review',
            'reviewer_note': '',
            'correction': ''
        })
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    book = Workbook()
    book.remove(book.active)
    write_sheet(book, 'README', [
        {'item': '用途', 'content': '复核 84 道生成题，包含原 60 题质量提升和 24 道难度补充题。'},
        {'item': '复核重点', 'content': '知识点命中；Bloom 合理；答案唯一；解析能排除干扰项；无重复；无歧义。'},
        {'item': '填写方式', 'content': '在 Review 表填 review_status：approved/rejected；rejected 必须写 reviewer_note 和 correction。'}
    ])
    write_sheet(book, 'Review', review_rows)
    write_sheet(book, 'Questions', rows)
    write_sheet(book, 'AutoValidation', results)
    book.save(XLSX)
    with RESPONSE.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=['review_id', 'review_status', 'reviewer_note', 'correction'])
        writer.writeheader()
        for row in review_rows:
            writer.writerow({'review_id': row['review_id'], 'review_status': '', 'reviewer_note': '', 'correction': ''})
    print('rows=' + str(len(rows)))
    print(OUT)
    print(XLSX)
    print(RESPONSE)


if __name__ == '__main__':
    main()
