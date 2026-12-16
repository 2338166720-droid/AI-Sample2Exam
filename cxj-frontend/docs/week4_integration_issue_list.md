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

---

## P7 三人 E2E 联调问题清单（2026-12-15）

- 联调集成分支基线：`feature/mvp-wednesday @ 8584b8a`
- P7 第一轮全流程执行人：DyH（邓誉华）
- 覆盖链路：选择条件 → 生成 / 组卷 → 展示试卷 → 导出试卷（离线无 Key + 真实 LLM 单题 + Edge 无头浏览器）
- 处理原则：P0 阻塞项登记并明确负责人；DyH 仅修复本人负责的后端/数据范围，不修改队友分支或队友前端文件，前端问题转交 CxJ 修复；P1 / P2 非阻塞项记录于此，需在 P8 冻结前知会对应负责人。

| 编号 | 页面/接口 | 期望结果 | 实际结果 | 复现步骤 | 严重级别 | 负责人 | 状态 |
|---|---|---|---|---|---|---|---|
| P7-01 | `POST /api/paper/compose-preview`、`POST /api/papers/personalized-preview` | 按 `subject_ratios` / `question_type_ratios`（中文题型）分配题量，四科分布与题型分布检查通过，`actual_type_distribution` 与中文题型口径一致 | `FrozenQuestionBank.compose` 用题库原始 `question_type=single_choice` 对比中文比例键，导致 `type_counts` 为空后按题库顺序回退选题，四科比例与个性化权重失效；`actual_type_distribution` 返回英文键 | 使用 `mvp_input_examples_v1.json` 第 3 组（10 题 20 分、四科各 0.25、单选题 1.0）调用 `compose-preview`，`四科分布` 的 `passed=false`，实际题目只来自数据结构 | P0 | DyH | 已修复：统一题型归一、比例按可用题型归一分配、分值兼容中文/原始题型；`actual_type_distribution` 统一中文 |
| P7-02 | 前端组卷页默认参数（`/app/#compose`） | 不修改默认参数直接提交可返回正常预览卷（10 题 / 20 分） | 页面默认 `47 题 / 150 分 / 综合题比例 0.15`；MVP 184 题可用池均为单选题且默认 2 分/题，返回 `success=false`，总分 150 vs 94、四科分布未满足 | 打开 `/app/#compose`，不修改任何字段，点击“生成组卷预览” | P0 | CxJ | 待修复（DyH 未修改队友前端文件；已撤回代修改动，建议 CxJ 对齐 `mvp_input_examples` 将默认值改为 10 题 / 20 分 / 单选题 1.00 / 综合题 0.00） |
| P7-03 | 生成页失败提示（`/app/#generation`） | 失败时展示 `data.note`、`msg` 与 `request_id` | 后端 `msg` 含 `request_id`，但前端 `statusMessage` 优先取 `data.note`、其次 `payload.msg`，页面仅显示 note，看不到 `request_id` | 生成页知识点填 `KP-999999` 提交，查看失败提示 | P1 | CxJ | 待修复（DyH 未修改队友前端文件；已撤回代修改动，建议 CxJ 从响应 `msg` 中提取并展示 `request_id`） |
| P7-04 | `POST /api/paper/compose-preview` 的 `constraint_report` | `IRT难度分布.expected` 与请求 `difficulty_distribution` 一致 | `apply_irt_calibration_to_result` 固定按 `0.30/0.50/0.20` 生成期望，自定义难度比例时报告 expected 与请求字段不一致 | 以 `difficulty_distribution={"easy":0.2,"medium":0.6,"hard":0.2}` 调用 `compose-preview` | P1 | DyH | 已修复：将 `params.difficulty_distribution` 传入 IRT 校准约束报告 |
| P7-05 | 生成页题型下拉（`/app/#generation`） | MVP 生成只支持单选题时，页面仅展示单选题或明确禁用综合应用题 | `#gen-type` 保留“综合应用题”选项，选择后 `/api/generation/request` 返回 `success=false`（有中文失败提示与 `request_id`，页面不崩溃） | 生成页题型选择“综合应用题”提交 | P1 | CxJ | 待修复：P8 前收敛选项或显示 MVP 限制说明，不阻塞默认单选题链路 |
| P7-06 | 官方试卷蓝图选择（`/app/#compose`） | 选择官方蓝图可组卷，或明确提示不适用于 MVP 单选题池 | 官方蓝图题量 9–222、总分口径来自旧 846 题库（如 `BP-数据结构-overall` 220 题 / 100 分）；MVP 184 单选池下选择蓝图会触发题量/总分等硬约束冲突，页面保留冲突报告不崩溃 | `/app/#compose` 选择任一官方蓝图提交；或 `compose-preview` 传 `blueprint_id=BP-数据结构-overall` | P1 | CxJ / DyH | 已知限制：MVP 演示以自定义参数 10 题 20 分为准；后续迭代再适配/禁用旧蓝图 |
| P7-07 | `GET /favicon.ico` | 页面加载无资源 404 | 打开 `/app/` 时浏览器记录 1 条 `favicon.ico` 404，页面 JS 无异常、全链路功能正常 | 打开 `/app/` 查看浏览器网络/控制台日志 | P2 | CxJ | 待处理：不影响演示，可后续补 favicon 或忽略 |
| P7-08 | `POST /api/paper/compose-preview` 的 `IRT难度分布` 检查 | 默认 10 题 20 分组卷的约束报告全部通过，或将该指标标为建议项 | 默认组卷 `success=true`、题量/总分/四科分布/题型分布/知识点/难度分布均通过，但 `IRT难度分布` 因 184 题可用池的难度分布偏 medium（实测偏差约 0.20–0.30 > 0.15）显示“未满足” | 打开 `/app/#compose` 默认提交，展开约束检查 | P2 | HJY / DyH | 已知数据分布限制：不阻塞题量/总分硬约束、导出与演示；可在 P8 说明或后续调整难度池 |

