const state = {
  page: 1,
  pageSize: 20,
  pages: 1,
  facets: null,
  lastPaper: null,
  detailCache: {}
};

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, char => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[char]);
}

function parseWeightInput(value) {
  const weights = {};
  for (const part of value.split(/[,，\s]+/).filter(Boolean)) {
    const [kpId, rawWeight] = part.split(/[=:]/);
    const weight = Number(rawWeight);
    if (kpId && Number.isFinite(weight)) {
      weights[kpId.trim()] = Math.max(0, Math.min(1, weight));
    }
  }
  return weights;
}

function toast(message, isError = false) {
  const el = $("#toast");
  el.textContent = message;
  el.style.background = isError ? "#7d302c" : "#172a32";
  el.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => el.classList.remove("show"), 3200);
}

async function api(path, options = {}) {
  const response = await fetch(path, options);
  let payload;
  try {
    payload = await response.json();
  } catch {
    throw new Error(`HTTP ${response.status}：后端返回了非 JSON 内容`);
  }
  if (!response.ok) {
    throw new Error(payload.detail ? JSON.stringify(payload.detail) : `HTTP ${response.status}`);
  }
  if (typeof payload.success !== "boolean") {
    throw new Error("响应不符合 BaseResponse 契约");
  }
  if (!payload.success && !options.allowFailure) {
    throw new Error(payload.msg || "请求失败");
  }
  return payload;
}

function showPage(pageId, updateHash = true) {
  $$(".page").forEach(page => page.classList.toggle("active", page.id === pageId));
  $$(".nav").forEach(button => button.classList.toggle("active", button.dataset.page === pageId));
  if (updateHash && location.hash !== `#${pageId}`) {
    history.replaceState(null, "", `#${pageId}`);
  }
  window.scrollTo({ top: 0, behavior: "smooth" });
  if (pageId === "review") loadPendingReviews();
  if (pageId === "metrics") loadMetrics();
}

window.addEventListener("hashchange", () => {
  const pageId = location.hash.slice(1);
  if ($(`#${pageId}.page`)) showPage(pageId, false);
});

document.addEventListener("click", event => {
  const go = event.target.closest("[data-go]");
  if (go) showPage(go.dataset.go);
  const nav = event.target.closest("[data-page]");
  if (nav) showPage(nav.dataset.page);
});

async function loadHealth() {
  try {
    const payload = await api("/health");
    const data = payload.data;
    $("#api-status").className = "pill success";
    $("#api-status").textContent = "后端已连接";
    $("#dashboard-stats").innerHTML = [
      ["主题库", data.dataset_questions, "可浏览冻结题"],
      ["生成种子", data.seed_questions, "增强单选种子题"],
      ["误解标签", data.misconception_tags, "与知识点对齐"],
      ["官方蓝图", data.blueprints, "可选题卷结构"]
    ].map(([label, value, note]) => `
      <article class="stat"><span>${label}</span><strong>${value}</strong><small>${note}</small></article>
    `).join("");
    $("#health-details").innerHTML = `
      <div class="health-row"><span>难度元数据</span><strong>${data.difficulty_metadata_total} 题</strong></div>
      <div class="health-row"><span>RAG 语料</span><strong>${data.rag_corpus_chunks} 条</strong></div>
      <div class="health-row"><span>已审核</span><strong>${data.reviewed_questions} 题</strong></div>
      <div class="health-row"><span>含图题缺资源</span><strong>${data.image_gap_total} 题</strong></div>
      <div class="health-row"><span>2026 Blind Test</span><strong>${data.blind_test_total} 题</strong></div>
      <div class="health-row"><span>图片资源</span><strong>${data.image_gap_total === 0 ? "已补齐" : `${data.image_gap_total} 题缺失`}</strong></div>
    `;
  } catch (error) {
    $("#api-status").className = "pill error";
    $("#api-status").textContent = "后端连接失败";
    $("#health-details").innerHTML = `<div class="error-box">${escapeHtml(error.message)}</div>`;
  }
}

async function loadFacets() {
  const payload = await api("/api/questions/facets");
  state.facets = payload.data;
  const subjects = Object.keys(state.facets.subjects);
  $("#filter-subject").insertAdjacentHTML("beforeend", subjects.map(value => `<option>${escapeHtml(value)}</option>`).join(""));
  $("#gen-subject").insertAdjacentHTML("beforeend", subjects.map(value => `<option>${escapeHtml(value)}</option>`).join(""));
  $("#filter-type").insertAdjacentHTML("beforeend", Object.keys(state.facets.question_types).map(value => `<option>${escapeHtml(value)}</option>`).join(""));
  $("#filter-year").insertAdjacentHTML("beforeend", Object.keys(state.facets.years).sort((a, b) => b - a).map(value => `<option>${value}</option>`).join(""));
  $("#misconception-options").innerHTML = (state.facets.misconception_tags || [])
    .map(tag => `<option value="${escapeHtml(tag.tag_id)}">${escapeHtml(tag.tag_name)}</option>`)
    .join("");
}

async function loadBlueprints() {
  const payload = await api("/api/blueprints");
  state.blueprints = payload.data;
  $("#compose-blueprint").insertAdjacentHTML(
    "beforeend",
    payload.data.map(item => {
      const label = item.scope === "year_overall"
        ? `${item.year} 年整卷 · ${item.question_count} 题`
        : item.scope === "subject_overall"
          ? `${item.subject}总览 · ${item.question_count} 题`
          : `${item.subject} ${item.year} · ${item.question_count} 题`;
      return `<option value="${escapeHtml(item.blueprint_id)}">${escapeHtml(label)}</option>`;
    }).join("")
  );
}

function questionMeta(item) {
  return `
    <div class="meta">
      <span>${escapeHtml(item.subject)}</span>
      <span>${item.year}-${String(item.question_number).padStart(3, "0")}</span>
      <span>${escapeHtml(item.question_type)}</span>
      ${item.knowledge_points.map(kp => `<span>${escapeHtml(kp.kp_id)} ${escapeHtml(kp.kp_name)}</span>`).join("")}
      ${(item.misconception_tags || []).map(tag => `<span>${escapeHtml(tag.tag_id)} ${escapeHtml(tag.tag_name)}</span>`).join("")}
      ${item.difficulty ? `<span>${escapeHtml(item.difficulty)}</span>` : `<span class="warn">难度未校准</span>`}
      ${item.seed_priority ? `<span class="good">种子 ${escapeHtml(item.seed_priority)}</span>` : ""}
      ${item.blind_test ? `<span class="warn">Blind Test</span>` : ""}
      ${item.review_decision ? `<span class="good">审核：${escapeHtml(item.review_decision)}</span>` : ""}
      ${item.has_images ? `<span class="${item.images_available ? "" : "warn"}">${item.images_available ? "含图" : "缺图"}</span>` : ""}
    </div>
  `;
}

function renderQuestionDetail(item) {
  const usageLabels = {
    stem: "题干配图",
    option: "选项配图",
    explanation: "解析配图",
    shared_context: "共享材料配图",
    other: "题目配图"
  };
  return `
    <pre>${escapeHtml(item.stem_text)}</pre>
    ${item.options.length ? `
      <div class="options-grid">
        ${item.options.map(option => `
          <div class="option-box">
            <b>${escapeHtml(option.label)}.</b>
            ${escapeHtml(option.text)}
          </div>
        `).join("")}
      </div>
    ` : `<p><b>题型：</b>综合应用题，无选项</p>`}
    <p><b>答案：</b>${escapeHtml(item.answer)}</p>
    <p><b>解析：</b>${escapeHtml(item.explanation_text)}</p>
    <p><b>知识点：</b>${item.knowledge_points.map(kp => `${escapeHtml(kp.kp_id)} ${escapeHtml(kp.kp_name)}`).join("；") || "未标注"}</p>
    <p><b>标签：</b>${item.tags.map(escapeHtml).join("；") || "无"}</p>
    ${(item.image_resources || []).length ? `
      <div class="question-images">
        ${item.image_resources.map(resource => resource.available ? `
          <figure>
            <img src="${escapeHtml(resource.url)}" alt="${escapeHtml(usageLabels[resource.usage] || "题目配图")}" loading="lazy">
            <figcaption>${escapeHtml(usageLabels[resource.usage] || "题目配图")}</figcaption>
          </figure>
        ` : `
          <div class="error-box">图片资源缺失：${escapeHtml(resource.path)}</div>
        `).join("")}
      </div>
    ` : ""}
    ${item.options.length ? `
      <div class="question-actions">
        <button class="btn small" type="button" data-validate-question="${escapeHtml(item.question_id)}">运行质量流水线</button>
      </div>
      <div class="validation-result" data-validation-result="${escapeHtml(item.question_id)}"></div>
    ` : `<div class="empty-state">综合应用题暂不进入当前 MCQuestion 验证接口。</div>`}
  `;
}

async function loadQuestionDetail(questionId, panel) {
  if (panel.dataset.loaded === "true") return;
  panel.innerHTML = `<div class="empty-state">正在加载完整题目…</div>`;
  const payload = await api(`/api/questions/${encodeURIComponent(questionId)}`);
  state.detailCache[questionId] = payload.data;
  panel.innerHTML = renderQuestionDetail(payload.data);
  panel.dataset.loaded = "true";
}

document.addEventListener("click", async event => {
  const button = event.target.closest("[data-validate-question]");
  if (!button) return;
  const questionId = button.dataset.validateQuestion;
  const resultBox = document.querySelector(`[data-validation-result="${CSS.escape(questionId)}"]`);
  let item = state.detailCache[questionId];
  if (!item) {
    const payload = await api(`/api/questions/${encodeURIComponent(questionId)}`);
    item = payload.data;
    state.detailCache[questionId] = item;
  }
  if (!item.options.length) return;
  button.disabled = true;
  button.textContent = "质量评估中…";
  const question = {
    question_id: item.question_id,
    question_type: "multiple_choice",
    stem: item.stem_text,
    options: Object.fromEntries(item.options.map(option => [option.label, option.text])),
    answer: item.answer,
    knowledge_point: item.knowledge_points[0]?.kp_name || "未标注知识点",
    difficulty: item.difficulty || "medium",
    bloom_level: item.bloom_level || "understand",
    misconception_tag: item.misconception_tags[0]?.tag_name || null,
    analysis: item.explanation_text,
    source: "frozen_408"
  };
  try {
    const payload = await api("/api/quality/report", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, question_pool: [] })
    });
    const quality = payload.data;
    const report = quality.validation_report;
    const difficulty = quality.difficulty_params;
    const statusClass = quality.review_status === "passed"
      ? "valid"
      : quality.review_status === "pending_review"
        ? "pending"
        : "invalid";
    const statusLabel = {
      passed: "质量流水线通过",
      pending_review: "进入人工审核",
      failed: "质量验证失败"
    }[quality.review_status] || quality.review_status;
    resultBox.innerHTML = `
      <div class="validation-box ${statusClass}">
        <strong>${escapeHtml(statusLabel)}</strong>
        <span>综合置信度 ${quality.combined_confidence}</span>
        <p>Schema：${report.schema_valid ? "通过" : "失败"} · 答案唯一：${report.answer_unique ? "通过" : "失败"} · 重复检测：${report.semantic_duplicate ? "通过" : "失败"} · 知识点：${report.knowledge_match ? "通过" : "失败"}</p>
        ${difficulty ? `<p>IRT：b=${difficulty.difficulty_value} · a=${difficulty.discrimination} · 方法=${escapeHtml(difficulty.calibrate_method)}</p>` : ""}
        <p>流水线：${quality.pipeline_steps.map(escapeHtml).join(" → ")}</p>
        ${quality.fail_reasons.length ? `<ul>${quality.fail_reasons.map(reason => `<li>${escapeHtml(reason)}</li>`).join("")}</ul>` : ""}
      </div>
    `;
    loadMetrics();
  } catch (error) {
    resultBox.innerHTML = `<div class="error-box">${escapeHtml(error.message)}</div>`;
  } finally {
    button.disabled = false;
    button.textContent = "重新运行质量流水线";
  }
});

async function loadQuestions(page = state.page) {
  state.page = page;
  const params = new URLSearchParams({
    page: state.page,
    page_size: state.pageSize,
    sort: "year_desc"
  });
  const mapping = [
    ["filter-search", "search"], ["filter-subject", "subject"], ["filter-type", "question_type"],
    ["filter-year", "year_from"], ["filter-review", "review_status"], ["filter-images", "has_images"]
  ];
  for (const [id, key] of mapping) {
    const value = $(`#${id}`).value.trim();
    if (value) {
      params.set(key, value);
      if (id === "filter-year") params.set("year_to", value);
    }
  }
  const payload = await api(`/api/questions?${params}`);
  const data = payload.data;
  state.pages = data.pages;
  $("#question-meta").textContent = `共 ${data.total} 题 · 第 ${data.page}/${Math.max(data.pages, 1)} 页 · ${data.stats.image_gap_total} 道含图题缺资源`;
  $("#page-label").textContent = `${data.page} / ${Math.max(data.pages, 1)}`;
  $("#prev-page").disabled = data.page <= 1;
  $("#next-page").disabled = data.page >= data.pages;
  $("#question-list").innerHTML = data.items.length ? data.items.map(item => `
    <article class="question-item ${item.blind_test ? "blind" : ""}" data-question-id="${escapeHtml(item.question_id)}">
      ${questionMeta(item)}
      <h3>${escapeHtml(item.stem_preview)}</h3>
      <div class="question-actions">
        <button class="btn small" type="button" data-detail="${escapeHtml(item.question_id)}">查看详情</button>
        <button class="btn small" type="button" data-review="${escapeHtml(item.question_id)}">审核</button>
      </div>
      <div class="detail-panel" hidden></div>
    </article>
  `).join("") : `<div class="empty-state">没有符合筛选条件的题目。</div>`;
}

document.addEventListener("click", async event => {
  const detailButton = event.target.closest("[data-detail]");
  if (detailButton) {
    const card = detailButton.closest(".question-item");
    const panel = $(".detail-panel", card);
    panel.hidden = !panel.hidden;
    if (!panel.dataset.loaded) {
      try {
        await loadQuestionDetail(detailButton.dataset.detail, panel);
      } catch (error) {
        panel.innerHTML = `<div class="error-box">${escapeHtml(error.message)}</div>`;
      }
    }
  }
  const reviewButton = event.target.closest("[data-review]");
  if (reviewButton) {
    showPage("review");
    toast(`题目 ${reviewButton.dataset.review} 已加入待审核队列`);
  }
});

$("#question-filters").addEventListener("submit", event => {
  event.preventDefault();
  loadQuestions(1).catch(error => toast(error.message, true));
});
$("#prev-page").addEventListener("click", () => loadQuestions(state.page - 1).catch(error => toast(error.message, true)));
$("#next-page").addEventListener("click", () => loadQuestions(state.page + 1).catch(error => toast(error.message, true)));
$("#refresh-questions").addEventListener("click", () => loadQuestions(1).catch(error => toast(error.message, true)));

$("#upload-form").addEventListener("submit", async event => {
  event.preventDefault();
  const file = $("#exam-file").files[0];
  if (!file) return;
  const form = new FormData();
  form.append("file", file);
  form.append("subject", $("#upload-subject").value);
  $("#upload-state").className = "pill warning";
  $("#upload-state").textContent = "上传中";
  try {
    const payload = await api("/api/exams/upload", { method: "POST", body: form });
    const data = payload.data;
    $("#upload-state").className = "pill success";
    $("#upload-state").textContent = "已保存";
    $("#upload-result").innerHTML = `
      <div class="health-row"><span>原文件</span><strong>${escapeHtml(data.original_name)}</strong></div>
      <div class="health-row"><span>大小</span><strong>${(data.size_bytes / 1024).toFixed(1)} KB</strong></div>
      <div class="health-row"><span>上传 ID</span><strong>${escapeHtml(data.upload_id)}</strong></div>
      <div class="error-box">${escapeHtml(data.message)}</div>
    `;
    toast("文件已保存到本地运行目录");
  } catch (error) {
    $("#upload-state").className = "pill error";
    $("#upload-state").textContent = "上传失败";
    $("#upload-result").innerHTML = `<div class="error-box">${escapeHtml(error.message)}</div>`;
  }
});

$("#generate-form").addEventListener("submit", async event => {
  event.preventDefault();
  $("#generation-state").className = "pill warning";
  $("#generation-state").textContent = "生成中";
  const knowledge = $("#gen-knowledge").value.split(/[,，\s]+/).filter(Boolean);
  const misconceptionTags = $("#gen-misconception").value.split(/[,，\s]+/).filter(Boolean);
  const body = {
    subject: $("#gen-subject").value || null,
    question_types: [$("#gen-type").value],
    knowledge_points: knowledge,
    misconception_tag_ids: misconceptionTags,
    difficulty: $("#gen-difficulty").value || null,
    year_from: Number($("#gen-year-from").value),
    year_to: Number($("#gen-year-to").value),
    count: Number($("#gen-count").value),
    include_blind_test: $("#gen-blind").checked,
    seed: 2026
  };
  try {
    const payload = await api("/api/generation/request", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      allowFailure: true
    });
    const data = payload.data;
    $("#generation-state").className = payload.success ? "pill success" : "pill error";
    $("#generation-state").textContent = payload.success ? `${data.selected_count} 道` : "无结果";
    $("#generation-result").innerHTML = `
      <div class="result-card">
        <div class="error-box">${escapeHtml(data.note)}</div>
        <div class="health-row"><span>任务 ID</span><strong>${escapeHtml(data.job_id)}</strong></div>
        <div class="health-row"><span>检索模式</span><strong>${escapeHtml(data.retrieval_mode)}</strong></div>
        <div class="health-row"><span>检索条件</span><strong>${escapeHtml(data.retrieval_query || "元数据筛选")}</strong></div>
        <div class="result-list">${data.items.map(item => `
          <article>
            ${questionMeta(item)}
            <b>${escapeHtml(item.stem_preview)}</b>
            <div class="question-actions">
              <button class="btn small" type="button" data-review="${escapeHtml(item.question_id)}">进入人工审核</button>
            </div>
          </article>
        `).join("")}</div>
      </div>
    `;
  } catch (error) {
    $("#generation-state").className = "pill error";
    $("#generation-state").textContent = "失败";
    $("#generation-result").innerHTML = `<div class="error-box">${escapeHtml(error.message)}</div>`;
  }
});

async function loadPendingReviews() {
  $("#review-meta").textContent = "正在加载审核队列…";
  try {
    const payload = await api("/api/reviews/pending?page=1&page_size=20");
    const data = payload.data;
    $("#review-meta").textContent = `待审核 ${data.total} 题（显示前 ${data.items.length} 题）`;
    $("#review-list").innerHTML = data.items.map(item => `
      <article class="question-item">
        ${questionMeta(item)}
        <h3>${escapeHtml(item.stem_preview)}</h3>
        <div class="question-actions">
          <button class="btn small" data-review-detail="${escapeHtml(item.question_id)}">展开全题</button>
          <button class="btn small green" data-decision="approve" data-id="${escapeHtml(item.question_id)}">通过</button>
          <button class="btn small" data-decision="return" data-id="${escapeHtml(item.question_id)}">退回修改</button>
          <button class="btn small danger" data-decision="reject" data-id="${escapeHtml(item.question_id)}">拒绝</button>
        </div>
        <div class="detail-panel" hidden></div>
      </article>
    `).join("");
  } catch (error) {
    $("#review-list").innerHTML = `<div class="error-box">${escapeHtml(error.message)}</div>`;
  }
}

document.addEventListener("click", async event => {
  const button = event.target.closest("[data-decision]");
  if (!button) return;
  const decision = button.dataset.decision;
  const reason = decision === "approve" ? "" : prompt("请输入拒绝或退回原因");
  if (decision !== "approve" && !reason) return;
  try {
    await api(`/api/questions/${encodeURIComponent(button.dataset.id)}/review`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ decision, reason_code: decision === "approve" ? null : "teacher_review", comment: reason || null, reviewer: "陈星洁" })
    });
    toast("审核结果已保存");
    loadPendingReviews();
    loadHealth();
  } catch (error) {
    toast(error.message, true);
  }
});

$("#refresh-review").addEventListener("click", loadPendingReviews);

$("#compose-blueprint").addEventListener("change", event => {
  const blueprint = (state.blueprints || []).find(item => item.blueprint_id === event.target.value);
  if (!blueprint) return;
  const exam = blueprint.exam_blueprint;
  $("#paper-title").value = exam.exam_title || "408 个性化模考卷";
  $("#paper-count").value = blueprint.question_count;
  const typeRatios = exam.question_type_ratio || {};
  $("#type-single").value = Number(typeRatios.multiple_choice || 0).toFixed(2);
  $("#type-comprehensive").value = Number(typeRatios.short_answer || 0).toFixed(2);
  const difficulties = exam.difficulty_distribution || {};
  $("#difficulty-easy").value = Number(difficulties.easy || 0).toFixed(2);
  $("#difficulty-medium").value = Number(difficulties.medium || 0).toFixed(2);
  $("#difficulty-hard").value = Number(difficulties.hard || 0).toFixed(2);
  if (blueprint.year) {
    $("#paper-year-from").value = blueprint.year;
    $("#paper-year-to").value = blueprint.year;
  }
});

$("#compose-form").addEventListener("submit", async event => {
  event.preventDefault();
  $("#compose-state").className = "pill warning";
  $("#compose-state").textContent = "组卷中";
  const body = {
    blueprint_id: $("#compose-blueprint").value || null,
    paper_title: $("#paper-title").value,
    total_score: Number($("#paper-score").value),
    question_count: Number($("#paper-count").value),
    subject_ratios: {
      "数据结构": Number($("#ratio-ds").value),
      "计算机组成原理": Number($("#ratio-co").value),
      "操作系统": Number($("#ratio-os").value),
      "计算机网络": Number($("#ratio-cn").value)
    },
    question_type_ratios: {
      "单选题": Number($("#type-single").value),
      "综合应用题": Number($("#type-comprehensive").value)
    },
    difficulty_distribution: {
      easy: Number($("#difficulty-easy").value),
      medium: Number($("#difficulty-medium").value),
      hard: Number($("#difficulty-hard").value)
    },
    knowledge_point_ids: $("#compose-knowledge").value.split(/[,，\s]+/).filter(Boolean),
    personalization_weights: parseWeightInput($("#personalization-weights").value),
    only_approved: $("#compose-only-approved").checked,
    question_pool_ids: [],
    year_from: Number($("#paper-year-from").value),
    year_to: Number($("#paper-year-to").value),
    ratio_basis: $("#ratio-basis").value,
    time_limit: Number($("#paper-time").value),
    include_blind_test: $("#compose-blind").checked,
    seed: 2026
  };
  try {
    const payload = await api("/api/paper/compose-preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      allowFailure: true
    });
    state.lastPaper = payload.data;
    $("#compose-state").className = payload.success ? "pill success" : "pill warning";
    $("#compose-state").textContent = payload.success ? "完成" : "有冲突";
    $("#compose-result").innerHTML = `
      <div class="result-card">
        <div class="health-row"><span>试卷 ID</span><strong>${escapeHtml(payload.data.paper_id)}</strong></div>
        <div class="health-row"><span>题量 / 实际得分</span><strong>${payload.data.question_count_actual} / ${payload.data.total_score_actual}</strong></div>
        <div>${payload.data.constraint_report.map(item => `
          <div class="constraint-row"><span>${escapeHtml(item.name)}</span><span>${escapeHtml(item.message)}</span><span class="pill ${item.passed ? "success" : "warning"}">${item.passed ? "通过" : "未满足"}</span></div>
        `).join("")}</div>
        <div class="result-list">${payload.data.selected_items.slice(0, 10).map(item => `<article>${questionMeta(item)}<b>${escapeHtml(item.stem_preview)}</b></article>`).join("")}</div>
        <button class="btn primary" id="reserve-export" type="button">预留导出任务</button>
      </div>
    `;
  } catch (error) {
    $("#compose-state").className = "pill error";
    $("#compose-state").textContent = "失败";
    $("#compose-result").innerHTML = `<div class="error-box">${escapeHtml(error.message)}</div>`;
  }
});

$("#personalized-generate").addEventListener("click", async () => {
  const weights = parseWeightInput($("#personalization-weights").value);
  if (!Object.keys(weights).length) {
    toast("请先填写薄弱知识点权重，例如 KP-006=0.9", true);
    return;
  }
  $("#compose-state").className = "pill warning";
  $("#compose-state").textContent = "生成个性化练习";
  try {
    const payload = await api("/api/papers/personalized-preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        student_id: "demo-student",
        paper_title: "408 薄弱知识点个性化练习",
        question_count: 10,
        total_score: 20,
        time_limit: 30,
        weak_knowledge_weights: weights,
        subject: null,
        only_approved: $("#compose-only-approved").checked,
        include_blind_test: false,
        seed: 2026
      }),
      allowFailure: true
    });
    state.lastPaper = payload.data;
    $("#compose-state").className = payload.success ? "pill success" : "pill warning";
    $("#compose-state").textContent = payload.success ? `${payload.data.question_count_actual} 道` : "题目不足";
    $("#compose-result").innerHTML = `
      <div class="result-card">
        <div class="health-row"><span>个性化试卷</span><strong>${escapeHtml(payload.data.paper_id)}</strong></div>
        <div class="health-row"><span>题量 / 得分</span><strong>${payload.data.question_count_actual} / ${payload.data.total_score_actual}</strong></div>
        <div class="health-row"><span>知识点覆盖</span><strong>${(payload.data.coverage_rate * 100).toFixed(0)}%</strong></div>
        <div class="result-list">${payload.data.selected_items.map(item => `<article>${questionMeta(item)}<b>${escapeHtml(item.stem_preview)}</b></article>`).join("")}</div>
      </div>
    `;
    loadMetrics();
  } catch (error) {
    $("#compose-state").className = "pill error";
    $("#compose-state").textContent = "失败";
    $("#compose-result").innerHTML = `<div class="error-box">${escapeHtml(error.message)}</div>`;
  }
});

document.addEventListener("click", async event => {
  const button = event.target.closest("[data-review-detail]");
  if (!button) return;
  const card = button.closest(".question-item");
  const panel = $(".detail-panel", card);
  const willOpen = panel.hidden;
  panel.hidden = !willOpen;
  button.textContent = willOpen ? "收起全题" : "展开全题";
  if (!willOpen) return;
  try {
    await loadQuestionDetail(button.dataset.reviewDetail, panel);
  } catch (error) {
    panel.innerHTML = `<div class="error-box">${escapeHtml(error.message)}</div>`;
  }
});

document.addEventListener("click", async event => {
  if (!event.target.closest("#reserve-export") || !state.lastPaper) return;
  try {
    const payload = await api("/api/papers/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ paper_id: state.lastPaper.paper_id, format: "pdf", include_answers: false, include_rubric: false })
    });
    toast(payload.msg);
  } catch (error) {
    toast(error.message, true);
  }
});

async function loadGeneratedQuestionMetrics() {
  try {
    const payload = await api("/api/metrics/questions/summary");
    const data = payload.data;
    $("#generated-metric-summary").innerHTML = `
      <div class="health-row"><span>题目总数</span><strong>${data.total_questions}</strong></div>
      <div class="health-row"><span>生成题 / 种子题</span><strong>${data.generated_questions} / ${data.seed_questions}</strong></div>
      <div class="health-row"><span>验证通过率</span><strong>${(data.validation_pass_rate * 100).toFixed(1)}%</strong></div>
      <div class="health-row"><span>生成请求成功率</span><strong>${(data.generation_request_success_rate * 100).toFixed(1)}%</strong></div>
      <div class="health-row"><span>知识点覆盖</span><strong>${data.knowledge_point_coverage} / 110</strong></div>
      <div class="health-row"><span>解析长度 平均 / 最短 / 最长</span><strong>${data.avg_analysis_length} / ${data.min_analysis_length} / ${data.max_analysis_length}</strong></div>
      <div class="health-row"><span>未标注</span><strong>难度 ${data.unclassified_counts.difficulty} · Bloom ${data.unclassified_counts.bloom}</strong></div>
    `;
    const distribution = (title, object) => `
      <h3>${title}</h3>
      ${Object.entries(object || {}).map(([key, value]) => `
        <div class="health-row"><span>${escapeHtml(key)}</span><strong>${value}</strong></div>
      `).join("") || '<div class="empty-state">暂无数据</div>'}
    `;
    $("#generated-metric-distributions").innerHTML = [
      distribution("难度", data.difficulty_distribution),
      distribution("学科", data.subject_distribution),
      distribution("Bloom", data.bloom_distribution),
      distribution("答案", data.answer_distribution),
      distribution("生成来源", data.source_distribution)
    ].join("");
  } catch (error) {
    $("#generated-metric-summary").innerHTML = `<div class="error-box">${escapeHtml(error.message)}</div>`;
  }
}

async function loadMetrics() {
  loadGeneratedQuestionMetrics();
  try {
    const payload = await api("/api/metrics/dashboard");
    const data = payload.data;
    const percent = value => value == null ? "N/A" : `${(value * 100).toFixed(1)}%`;
    $("#metrics-stats").innerHTML = [
      ["验证通过率", percent(data.validation_pass_rate), `${data.validation_run_total} 次验证`],
      ["教师批准率", percent(data.approval_rate), `${data.reviewed_total} 题已审核`],
      ["待审核", data.pending_review_total, "教师队列"],
      ["已生成试卷", data.composed_paper_total, `${data.generation_job_total} 个生成任务`]
    ].map(([label, value, note]) => `
      <article class="stat"><span>${label}</span><strong>${value}</strong><small>${note}</small></article>
    `).join("");

    $("#metrics-quality").innerHTML = `
      <div class="health-row"><span>主题库</span><strong>${data.question_total} 题</strong></div>
      <div class="health-row"><span>增强种子题</span><strong>${data.seed_question_total} 题</strong></div>
      <div class="health-row"><span>误解标签</span><strong>${data.misconception_tag_total} 条</strong></div>
      <div class="health-row"><span>试卷蓝图</span><strong>${data.blueprint_total} 套</strong></div>
      <div class="health-row"><span>含图但缺资源</span><strong>${data.image_gap_total} 题</strong></div>
      <div class="health-row"><span>质量报告</span><strong>${data.quality_report_total} 次</strong></div>
      <div class="health-row"><span>综合置信度均值</span><strong>${data.mean_combined_confidence == null ? "N/A" : data.mean_combined_confidence}</strong></div>
      <h3>质量状态分布</h3>${Object.entries(data.quality_status_distribution || {}).map(([key, value]) => `<div class="health-row"><span>${escapeHtml(key)}</span><strong>${value}</strong></div>`).join("") || '<div class="empty-state">暂无质量报告</div>'}
      <h3>失败原因分类</h3>${Object.entries(data.fail_category_distribution || {}).map(([key, value]) => `<div class="health-row"><span>${escapeHtml(key)}</span><strong>${value}</strong></div>`).join("") || '<div class="empty-state">暂无失败分类</div>'}
    `;

    const paper = data.latest_paper;
    if (!paper) {
      $("#metrics-paper-state").textContent = "暂无";
      $("#metrics-paper").innerHTML = `<div class="empty-state">还没有已生成的试卷。</div>`;
      return;
    }
    $("#metrics-paper-state").className = "pill success";
    $("#metrics-paper-state").textContent = "已生成";
    const distributionRows = object => Object.entries(object || {})
      .map(([key, value]) => `<div class="health-row"><span>${escapeHtml(key)}</span><strong>${value}</strong></div>`)
      .join("");
    $("#metrics-paper").innerHTML = `
      <div class="health-row"><span>标题</span><strong>${escapeHtml(paper.title)}</strong></div>
      <div class="health-row"><span>题量 / 得分</span><strong>${paper.question_count} / ${paper.total_score}</strong></div>
      <div class="health-row"><span>知识点覆盖</span><strong>${(paper.coverage_rate * 100).toFixed(1)}%</strong></div>
      <div class="health-row"><span>校准方法</span><strong>${escapeHtml((paper.calibration_methods || []).join(", ") || "未记录")}</strong></div>
      <h3>四科分布</h3>${distributionRows(paper.subject_distribution)}
      <h3>题型分布</h3>${distributionRows(paper.type_distribution)}
      <h3>难度分布</h3>${distributionRows(paper.difficulty_distribution)}
    `;
  } catch (error) {
    $("#metrics-paper").innerHTML = `<div class="error-box">${escapeHtml(error.message)}</div>`;
  }
}

$("#refresh-metrics").addEventListener("click", loadMetrics);

Promise.all([loadHealth(), loadFacets(), loadBlueprints()])
  .then(() => loadQuestions(1))
  .then(() => {
    const initialPage = location.hash.slice(1);
    if (initialPage && $(`#${initialPage}.page`)) showPage(initialPage, false);
  })
  .catch(error => toast(error.message, true));
