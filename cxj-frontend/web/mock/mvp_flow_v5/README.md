# MVP Flow v5 Mock 数据说明

本目录用于支撑前端串联和联调验收，不代表最终入库题库。

## 使用原则

1. 字段必须与 `docs/integration/hjy-week5/mvp_flow_contract_v5.md` 一致。
2. 前端可先用本目录数据跑通页面链路。
3. 后端可用本目录数据做契约测试。
4. 真实联调时再替换为接口返回。

## 文件清单

| 文件 | 用途 |
|---|---|
| `upload_success.json` | 上传成功响应 |
| `sample_analysis_success.json` | 样卷分析成功响应 |
| `sample_analysis_failed.json` | 样卷分析失败响应 |
| `generation_request_success.json` | 生成请求成功响应 |
| `generation_request_failed.json` | 生成请求失败响应 |
| `generation_batch_questions.json` | 当前批次 10 道候选题 |
| `review_decisions.json` | 10 道题的人工审核结果 |
| `personalized_preview_success.json` | 使用 6 道 approved 题组卷 |
| `paper_export_success.json` | 导出文件元数据 |

## 演示口径

```text
10 道 single_choice
6 道 approved
4 道 rejected
1 份 paper_id
DOCX / JSON 导出
```
