# 第四周前后端联调问题清单

- 记录日期：2026-12-09；最近更新：2026-12-13
- 对应联调阶段：第四周步骤 6
- 目的：集中记录接口、字段和性能问题，保证周五全链路联调可逐项关闭。

## 接口

| 编号 | 接口 | 问题 / 风险 | 前端处理 | 待对方确认 |
|---|---|---|---|---|
| API-01 | `POST /api/exams/upload` | 只保存文件，没有真实解析结果 | 显示 `parse_reserved`，不自动跳入蓝图 | 邓誉华、胡金燕 |
| API-02 | `POST /api/papers/export` | 原接口只返回 reserved | 新增文件下载接口，旧接口保留兼容 | 邓誉华 |
| API-03 | `GET /api/metrics/dashboard` | 最终版已补齐真实数据 | 前端已重新接入并渲染质量报告数、状态分布、组卷数和最近试卷 | 已关闭 |
| API-04 | `POST /api/quality/report` | 当前只完整支持 MCQuestion | 综合题不展示校准结果 | 邓誉华 |
| API-05 | `GET /api/metrics/stage4.csv` | 根应用接口不一致 | 阶段实验表改由前端基于可用指标接口生成 CSV | 已关闭 |

## 字段

| 编号 | 字段 | 现状 | 前端处理 |
|---|---|---|---|
| FIELD-01 | 生成题库 `question_type` | `单选题` 与 `single_choice` 混用 | 统一显示“单选题” |
| FIELD-02 | 种子题 `difficulty`、`bloom_level` | 数据已补齐，但展示口径待 HJY 确认 | 前端暂显示 `unlabeled`，不补默认值 |
| FIELD-03 | 图片 `usage` | 已区分 stem / option / explanation / shared_context | 详情按用途显示 |
| FIELD-04 | 错误详情 | 部分接口只返回文字 `msg` | 直接展示可读信息 |
| FIELD-05 | 导出状态 | 原状态只有 reserved | 新接口返回文件流并记录导出 artifact |

## 性能与稳定性

| 编号 | 现象 | 当前基线 | 后续动作 |
|---|---|---|---|
| PERF-01 | 首页并发加载多组数据 | 功能正常，低配设备首屏偏慢 | 增加缓存和延迟加载 |
| PERF-02 | IRT 校准耗时 | 5 题测试可完成 | 组卷时展示“校准中”状态 |
| PERF-03 | 全仓库测试 | 合并 DyH 后 166 项通过，LLM 配置相关测试被本地配置阻断 | 改为延迟加载配置 |
| PERF-04 | GitHub 同步 | 当前环境连接 GitHub 两次超时 | 网络恢复后拉取队友最新提交复核 |

## 已关闭

| 编号 | 问题 | 验证 |
|---|---|---|
| DONE-01 | 左侧导航和详情展开无响应 | 页面事件已接通 |
| DONE-02 | 试卷不能真正下载 | DOCX/JSON 下载测试通过 |
| DONE-03 | 比例错误只能在后端发现 | 前端提交前校验 |
| DONE-04 | 人工评分没有汇总入口 | 盲评 API、页面和阶段实验表已接通 |
| DONE-05 | 根应用没有指标 dashboard / stage4 CSV 路由 | 已改调 summary + experiment，并由前端生成阶段 CSV |
| DONE-06 | 服务端状态字段混用 | 质量流水线统一使用 `valid / pending_review / invalid`；题库仍保留 `passed / pending` |
| DONE-07 | 请求失败无可追踪编号 | 正常响应、服务端失败和网络失败均展示 `request_id` |
| DONE-08 | 严格组卷接口缺少 `seed` / `paper_id` | `ComposePaperRequest` 已补齐，响应保持严格 `ExamPaper` |
| DONE-09 | 试卷页扩展字段口径未确认 | `constraint_report` / IRT 分布 / selected_items 保留在 `compose-preview`；`score_per_question` 本轮不需要 |

