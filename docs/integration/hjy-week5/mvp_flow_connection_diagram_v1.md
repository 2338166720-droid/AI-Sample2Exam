# Sample2Exam 成品联通效果图 v1

更新时间：2026-12-16  
适用分支：`feature/mvp-wednesday`  
目标：展示最终成品的主链路联通逻辑，而不是展示内部实现细节。

---

## 1. 总体联通逻辑图

```mermaid
flowchart LR
    U[学生 / 教师] --> P1[01 上传样例卷]

    subgraph Step1[样例卷输入]
        P1 --> A1[POST /api/exams/upload]
        A1 --> D1[(upload_id)]
    end

    D1 --> P2[02 样卷分析]

    subgraph Step2[样卷分析]
        P2 --> A2[POST /api/exams/{upload_id}/analyze]
        A2 --> D2[(analysis_id + 知识点候选)]
        D2 --> A3[GET /api/exams/{upload_id}/analysis]
    end

    D2 --> P3[03 选择薄弱点]

    subgraph Step3[个性化生成]
        P3 --> A4[POST /api/generation/request]
        A4 --> D3[(job_id + 10 道候选题)]
        D3 --> A5[GET /api/generation/{job_id}]
    end

    D3 --> P4[04 人工审核]

    subgraph Step4[审核与分流]
        P4 --> A6[POST /api/generation/{job_id}/review]
        A6 --> R1{审核结果}
        R1 -- 6 approved --> D4[(approved question_id)]
        R1 -- 4 rejected --> D5[(rejected question_id)]
    end

    D4 --> P5[05 个性化组卷]

    subgraph Step5[组卷与导出]
        P5 --> A7[POST /api/papers/personalized-preview]
        A7 --> D6[(paper_id)]
        D6 --> A8[GET /api/papers/{paper_id}/export]
        A8 --> O1[DOCX]
        A8 --> O2[JSON]
    end

    D5 -. 不进入组卷 .-> P5
```

---

## 2. 用户操作时序图

```mermaid
sequenceDiagram
    autonumber
    actor U as 用户
    participant F as 前端页面
    participant B as 后端服务

    U->>F: 上传样例卷
    F->>B: POST /api/exams/upload
    B-->>F: upload_id
    F-->>U: 进入样卷分析

    U->>F: 触发样卷分析
    F->>B: POST /api/exams/{upload_id}/analyze
    B-->>F: analysis_id + 知识点候选
    F-->>U: 展示知识点 / 难度 / 题型分布

    U->>F: 选择薄弱知识点
    F->>B: POST /api/generation/request
    B-->>F: job_id + 10 道候选题
    F-->>U: 进入人工审核

    U->>F: 逐题审核
    F->>B: GET /api/generation/{job_id}
    B-->>F: 当前批次题目
    F->>B: POST /api/generation/{job_id}/review
    B-->>F: approve / reject 状态
    F-->>U: 审核统计与进入组卷入口

    U->>F: 触发个性化组卷
    F->>B: POST /api/papers/personalized-preview
    B-->>F: paper_id + 试卷预览
    F-->>U: 展示组卷结果

    U->>F: 导出 DOCX / JSON
    F->>B: GET /api/papers/{paper_id}/export
    B-->>U: 下载文件
```

---

## 3. 核心 ID 链

```mermaid
flowchart LR
    A[upload_id] --> B[analysis_id]
    B --> C[job_id]
    C --> D[question_id]
    D --> E[paper_id]
```

| ID | 含义 | 由谁产生 |
|---|---|---|
| `upload_id` | 一次样例卷上传 | 上传接口 |
| `analysis_id` | 一次样卷分析结果 | 样卷分析接口 |
| `job_id` | 一次 AI 生成批次 | 生成接口 |
| `question_id` | 批次内一道题 | 生成结果 |
| `paper_id` | 一份组卷结果 | 个性化组卷接口 |

---

## 4. 关键分流规则

```mermaid
flowchart TD
    A[生成 10 道候选题] --> B[自动校验]
    B --> C{是否通过}
    C -- 通过 --> D[进入当前批次候选池]
    C -- 不通过 --> E[失败样例]
    D --> F{人工审核}
    F -- approved --> G[进入个性化题池]
    F -- rejected --> H[记录原因，不进入组卷]
    G --> I[个性化组卷]
    I --> J[导出 DOCX / JSON]
```

---

## 5. 一句话说明

最终成品不是“题库选择题库”，而是：

```text
样例卷
→ 分析薄弱点
→ 按薄弱点生成
→ 人工确认质量
→ 只用 approved 题组卷
→ 导出可打开的试卷
```
