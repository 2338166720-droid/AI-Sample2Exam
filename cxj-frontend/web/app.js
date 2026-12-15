const state = {
  page: 1,
  pageSize: 20,
  pages: 1,
  facets: null,
  lastPaper: null,
  detailCache: {},
  blindPapersLoaded: false,
  generatedFacetsLoaded: false,
  generatedPage: 1,
  metricsSnapshot: null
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

function isVisibleQuestion(item) {
  return Boolean(item) && item.is_placeholder !== true;
}

function visibleQuestions(items) {
  return Array.isArray(items) ? items.filter(isVisibleQuestion) : [];
}

function generationSourceLabel(source) {
  return {
    llm: "实时 LLM 生成",
    cache: "LLM 缓存题",
    frozen: "冻结题库"
  }[source] || "无可用来源";
}

async function api(path, options = {}) {
  const requestId = `cxj-${globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(16).slice(2)}`}`;
  const headers = new Headers(options.headers || {});
  headers.set("X-Request-ID", requestId);
  let response;
  try {
    response = await fetch(path, { ...options, headers });
  } catch (error) {
    throw new Error(`${error.message || "网络请求失败"}（request_id=${requestId}）`);
  }
  const responseRequestId = response.headers.get("X-Request-ID") || requestId;
  const withRequestId = message => message.includes("request_id=")
    ? message
    : `${message}（request_id=${responseRequestId}）`;
  let payload;
  try {
    payload = await response.json();
  } catch {
    throw new Error(withRequestId(`HTTP ${response.status}：后端返回了非 JSON 内容`));
  }
  if (!response.ok) {
    throw new Error(withRequestId(
      payload.detail ? JSON.stringify(payload.detail) : `HTTP ${response.status}`
    ));
  }
  if (typeof payload.success !== "boolean") {
    throw new Error(withRequestId("响应不符合 BaseResponse 契约"));
  }
  if (!payload.success && !options.allowFailure) {
    throw new Error(withRequestId(payload.msg || "请求失败"));
  }
  return payload;
}

async function downloadFile(path, fallbackName) {
  const requestId = `cxj-${globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(16).slice(2)}`}`;
  let response;
  try {
    response = await fetch(path, {
      headers: { "X-Request-ID": requestId }
    });
  } catch (error) {
    throw new Error(`${error.message || "网络请求失败"}（request_id=${requestId}）`);
  }
  const responseRequestId = response.headers.get("X-Request-ID") || requestId;
  if (!response.ok) {
    let message = `HTTP ${response.status}`;
    try {
      const payload = await response.json();
      message = payload.msg || payload.detail || message;
    } catch {
      // Keep the HTTP status when the server did not return JSON.
    }
    throw new Error(
      message.includes("request_id=")
        ? message
        : `${message}（request_id=${responseRequestId}）`
    );
  }
  const disposition = response.headers.get("content-disposition") || "";
  const utf8Name = disposition.match(/filename\*=UTF-8''([^;]+)/i);
  const plainName = disposition.match(/filename="?([^";]+)"?/i);
  const filename = utf8Name
    ? decodeURIComponent(utf8Name[1])
    : plainName
      ? plainName[1]
      : fallbackName;
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
  return filename;
}

function validateRatioSet(label, ratios) {
  const total = Object.values(ratios).reduce((sum, value) => sum + value, 0);
  if (Math.abs(total - 1) > 0.02) {
    toast(`${label}比例之和应为 1.00，当前为 ${total.toFixed(2)}`, true);
    return false;
  }
  return true;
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
  if (pageId === "blind") loadBlindPage();
  if (pageId === "generated-bank") loadGeneratedBankPage();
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
  const payload = await api("/api/questions/facets?mvp_only=true");
  state.facets = payload.data;
  const subjects = Object.keys(state.facets.subjects);
  $("#filter-subject").insertAdjacentHTML("beforeend", subjects.map(value => `<option>${escapeHtml(value)}</option>`).join(""));
  $("#gen-subject").insertAdjacentHTML("beforeend", subjects.map(value => `<option>${escapeHtml(value)}</option>`).join(""));
  $("#filter-knowledge").insertAdjacentHTML("beforeend", (state.facets.knowledge_points || []).map(item => `<option value="${escapeHtml(item.kp_id)}">${escapeHtml(item.kp_id)} ${escapeHtml(item.kp_name)}</option>`).join(""));
  $("#filter-type").insertAdjacentHTML("beforeend", Object.keys(state.facets.question_types).map(value => `<option>${escapeHtml(value)}</option>`).join(""));
  $("#filter-year").insertAdjacentHTML("beforeend", Object.keys(state.facets.years).sort((a, b) => b - a).map(value => `<option>${value}</option>`).join(""));
  const difficultyLabels = { easy: "简单", medium: "中等", hard: "困难" };
  const difficultyLevels = state.facets.difficulty_levels || {};
  $("#filter-difficulty").innerHTML = `
    <option value="">全部难度</option>
    ${["easy", "medium", "hard"].map(value => {
      const count = difficultyLevels[value];
      return count == null ? "" : `<option value="${value}">${difficultyLabels[value]}</option>`;
    }).join("")}
  `;
  const bloomLevels = state.facets.bloom_levels || {};
  $("#filter-bloom").innerHTML = `
    <option value="">全部 Bloom</option>
    ${["remember", "understand", "apply", "analyze", "evaluate", "create"].map(value => {
      const count = bloomLevels[value];
      return count == null ? "" : `<option value="${value}">${value}</option>`;
    }).join("")}
  `;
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
  const knowledgePoints = item.knowledge_points || [];
  const misconceptionTags = item.misconception_tags || [];
  const validationClass = {
    passed: "good",
    pending: "warn",
    candidate: "",
    rejected: "warn"
  }[item.validation_status] || "";
  const seedMetadataPending = item.source_type === "seed";
  const difficulty = seedMetadataPending ? null : item.difficulty;
  const bloomLevel = seedMetadataPending ? null : item.bloom_level;
  return `
    <div class="meta">
      <span>${escapeHtml(item.subject)}</span>
      <span>${item.year ? `${item.year}-${String(item.question_number).padStart(3, "0")}` : escapeHtml(item.question_id)}</span>
      <span>${escapeHtml(item.question_type)}</span>
      ${item.primary_kp_id ? `<span>${escapeHtml(item.primary_kp_id)} ${escapeHtml(item.primary_kp_name || "")}</span>` : ""}
      ${knowledgePoints.map(kp => `<span>${escapeHtml(kp.kp_id)} ${escapeHtml(kp.kp_name)}</span>`).join("")}
      ${misconceptionTags.map(tag => `<span>${escapeHtml(tag.tag_id)} ${escapeHtml(tag.tag_name)}</span>`).join("")}
      ${difficulty ? `<span>${escapeHtml(difficulty)}</span>` : `<span class="warn">难度 unlabeled</span>`}
      ${bloomLevel ? `<span>Bloom ${escapeHtml(bloomLevel)}</span>` : `<span class="warn">Bloom unlabeled</span>`}
      ${item.validation_status ? `<span class="${validationClass}">验证 ${escapeHtml(item.validation_status)}</span>` : ""}
      ${item.source_type ? `<span>${escapeHtml(item.source_type)}</span>` : ""}
      ${item.source ? `<span class="good">${escapeHtml(generationSourceLabel(item.source))}</span>` : ""}
      ${item.is_placeholder ? `<span class="warn">占位题</span>` : ""}
      ${item.seed_priority ? `<span class="good">种子 ${escapeHtml(item.seed_priority)}</span>` : ""}
      ${item.blind_test ? `<span class="warn">Blind Test</span>` : ""}
      ${item.review_decision ? `<span class="good">审核：${escapeHtml(item.review_decision)}</span>` : ""}
      ${item.has_images ? `<span class="${item.images_available ? "" : "warn"}">${item.images_available ? "含图" : "缺图"}</span>` : ""}
    </div>
  `;
}

function questionDetailPath(questionId) {
  const suffix = $("#filter-scope").value === "mvp" ? "?mvp_only=true" : "";
  return `/api/questions/${encodeURIComponent(questionId)}${suffix}`;
}

function renderQuestionDetail(item) {
  const options = Array.isArray(item.options) ? item.options : [];
  const knowledgePoints = item.knowledge_points || [];
  const tags = item.tags || [];
  const misconceptionTags = item.misconception_tags || [];
  const seedMetadataPending = item.source_type === "seed";
  const difficulty = seedMetadataPending ? null : item.difficulty;
  const bloomLevel = seedMetadataPending ? null : item.bloom_level;
  const usageLabels = {
    stem: "题干配图",
    option: "选项配图",
    explanation: "解析配图",
    shared_context: "共享材料配图",
    other: "题目配图"
  };
  return `
    <pre>${escapeHtml(item.stem_text || "题干字段缺失")}</pre>
    ${options.length ? `
      <div class="options-grid">
        ${options.map(option => `
          <div class="option-box">
            <b>${escapeHtml(option.label)}.</b>
            ${escapeHtml(option.text)}
          </div>
        `).join("")}
      </div>
    ` : `<p><b>选项：</b>字段缺失</p>`}
    <p><b>答案：</b>${escapeHtml(item.answer || "缺失")}</p>
    <p><b>解析：</b>${escapeHtml(item.explanation_text || "解析字段缺失")}</p>
    <p><b>知识点：</b>${knowledgePoints.map(kp => `${escapeHtml(kp.kp_id)} ${escapeHtml(kp.kp_name)}`).join("；") || "未标注"}</p>
    <p><b>标签：</b>${tags.map(escapeHtml).join("；") || "无"}</p>
    <p><b>主知识点：</b>${escapeHtml(item.primary_kp_id || "未标注")} ${escapeHtml(item.primary_kp_name || "")}</p>
    <p><b>误解标签：</b>${misconceptionTags.map(tag => `${escapeHtml(tag.tag_id)} ${escapeHtml(tag.tag_name)}`).join("；") || "无"}</p>
    <p><b>难度 / Bloom：</b>${difficulty ? escapeHtml(difficulty) : "unlabeled"} / ${bloomLevel ? escapeHtml(bloomLevel) : "unlabeled"}</p>
    <p><b>来源 / 生成：</b>${escapeHtml(item.source_type || "unknown")} / ${escapeHtml(item.generation_status || "unknown")}</p>
    <p><b>验证状态：</b>${escapeHtml(item.validation_status || "unknown")}</p>
    ${item.generation_trace ? `<details><summary>生成追溯</summary><pre>${escapeHtml(JSON.stringify(item.generation_trace, null, 2))}</pre></details>` : ""}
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
    ${options.length ? `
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
  const payload = await api(questionDetailPath(questionId));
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
    const payload = await api(questionDetailPath(questionId));
    item = payload.data;
    state.detailCache[questionId] = item;
  }
  if (!Array.isArray(item.options) || !item.options.length) return;
  button.disabled = true;
  button.textContent = "质量评估中…";
  const question = {
    question_id: item.question_id,
    question_type: "multiple_choice",
    stem: item.stem_text || "题干字段缺失",
    options: Object.fromEntries(item.options.map(option => [option.label, option.text])),
    answer: item.answer,
    knowledge_point: (item.knowledge_points || [])[0]?.kp_name || "未标注知识点",
    difficulty: item.difficulty || "medium",
    bloom_level: item.bloom_level || "understand",
    misconception_tag: (item.misconception_tags || [])[0]?.tag_name || null,
    analysis: item.explanation_text || "解析字段缺失",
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
    const statusClass = quality.review_status === "valid"
      ? "valid"
      : quality.review_status === "pending_review"
        ? "pending"
        : "invalid";
    const statusLabel = {
      valid: "质量流水线通过",
      pending_review: "进入人工审核",
      invalid: "质量验证失败"
    }[quality.review_status] || quality.review_status;
    resultBox.innerHTML = `
      <div class="validation-box ${statusClass}">
        <strong>${escapeHtml(statusLabel)}</strong>
        <span>综合置信度 ${quality.combined_confidence}（${escapeHtml(quality.confidence_level || "N/A")}）</span>
        <p>Schema：${report.schema_valid ? "通过" : "失败"} · 答案唯一：${report.answer_unique ? "通过" : "失败"} · 重复检测：${report.semantic_duplicate ? "通过" : "失败"} · 知识点：${report.knowledge_match ? "通过" : "失败"}</p>
        ${difficulty ? `<p>IRT：b=${difficulty.difficulty_value} · a=${difficulty.discrimination} · 方法=${escapeHtml(difficulty.calibrate_method)}</p>` : ""}
        <p>流水线：${quality.pipeline_steps.map(escapeHtml).join(" → ")}</p>
        <p>耗时：${quality.elapsed_time == null ? "N/A" : `${quality.elapsed_time}s`}</p>
        <p>Warning：${(quality.warnings || []).length} 条 · Notice：${(quality.notices || []).length} 条（不计失败）</p>
        ${(quality.warnings || []).length ? `<ul>${quality.warnings.map(reason => `<li>Warning：${escapeHtml(reason)}</li>`).join("")}</ul>` : ""}
        ${(quality.notices || []).length ? `<ul>${quality.notices.map(reason => `<li>Notice：${escapeHtml(reason)}</li>`).join("")}</ul>` : ""}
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
  if ($("#filter-scope").value === "mvp") params.set("mvp_only", "true");
  const mapping = [
    ["filter-search", "search"], ["filter-subject", "subject"], ["filter-type", "question_type"],
    ["filter-knowledge", "knowledge_point"], ["filter-difficulty", "difficulty"],
    ["filter-bloom", "bloom_level"],
    ["filter-year", "year_from"], ["filter-review", "validation_status"],
    ["filter-placeholder", "is_placeholder"], ["filter-images", "has_images"]
  ];
  for (const [id, key] of mapping) {
    const value = $(`#${id}`).value.trim();
    if (value) {
      if (id === "filter-placeholder" && value === "all") {
        params.set("include_fallback", "true");
      } else {
        params.set(key, value);
      }
      if (id === "filter-year") params.set("year_to", value);
    }
  }
  const payload = await api(`/api/questions?${params}`);
  const data = payload.data;
  const items = visibleQuestions(data.items);
  const stats = data.stats || {};
  state.pages = data.pages;
  $("#question-meta").textContent = `共 ${data.total || 0} 题 · 第 ${data.page || 1}/${Math.max(data.pages || 1, 1)} 页 · ${stats.image_gap_total || 0} 道含图题缺资源`;
  $("#page-label").textContent = `${data.page} / ${Math.max(data.pages, 1)}`;
  $("#prev-page").disabled = data.page <= 1;
  $("#next-page").disabled = data.page >= data.pages;
  $("#question-list").innerHTML = items.length ? items.map(item => `
    <article class="question-item ${item.blind_test ? "blind" : ""}" data-question-id="${escapeHtml(item.question_id)}">
      ${questionMeta(item)}
      <h3>${escapeHtml(item.stem_preview)}</h3>
      <div class="question-actions">
        <button class="btn small" type="button" data-detail="${escapeHtml(item.question_id)}">查看详情</button>
        <button class="btn small" type="button" data-review="${escapeHtml(item.question_id)}">审核</button>
      </div>
      <div class="detail-panel" hidden></div>
    </article>
  `).join("") : `<div class="empty-state">没有符合当前 MVP 筛选条件的题目。可清空筛选或切换到 184 道可用题。</div>`;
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
    include_fallback: false,
    seed: 2026
  };
  try {
    const payload = await api("/api/generation/request", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      allowFailure: true
    });
    const data = payload.data || {};
    const items = visibleQuestions(data.items);
    const sourceLabel = generationSourceLabel(data.source);
    const statusParts = (payload.success ? [data.note] : [data.note, payload.msg])
      .filter(Boolean)
      .filter((value, index, values) => values.indexOf(value) === index);
    const statusMessage = statusParts.join("；") || "没有可展示的生成结果";
    const requestIdMatch = String(payload.msg || "").match(/request_id=([^）)\s]+)/);
    $("#generation-state").className = payload.success ? "pill success" : "pill error";
    $("#generation-state").textContent = payload.success ? `${items.length} 道` : "无结果";
    $("#generation-result").innerHTML = `
      <div class="result-card">
        <div class="${payload.success ? "empty-state" : "error-box"}">${escapeHtml(statusMessage)}</div>
        ${requestIdMatch ? `<div class="health-row"><span>Request ID</span><strong>${escapeHtml(requestIdMatch[1])}</strong></div>` : ""}
        <div class="health-row"><span>题目来源</span><strong>${escapeHtml(sourceLabel)}</strong></div>
        <div class="health-row"><span>任务 ID</span><strong>${escapeHtml(data.job_id || "无")}</strong></div>
        <div class="health-row"><span>执行模式</span><strong>${escapeHtml(data.mode || "无")}</strong></div>
        <div class="health-row"><span>检索模式</span><strong>${escapeHtml(data.retrieval_mode || "无")}</strong></div>
        <div class="health-row"><span>检索条件</span><strong>${escapeHtml(data.retrieval_query || "元数据筛选")}</strong></div>
        <div class="result-list">${items.map(item => {
          const options = Array.isArray(item.options) ? item.options : [];
          return `
          <article>
            ${questionMeta(item)}
            <b>${escapeHtml(item.stem_preview || item.stem_text || item.stem || "题干缺失")}</b>
            ${options.length ? `<details><summary>查看选项</summary><ol class="compact-list">${options.map(option => `<li>${escapeHtml(option.label || "")}. ${escapeHtml(option.text || "")}</li>`).join("")}</ol></details>` : ""}
            <div class="question-actions">
              <button class="btn small" type="button" data-review="${escapeHtml(item.question_id)}">进入人工审核</button>
            </div>
          </article>
        `; }).join("") || `<div class="empty-state">当前没有可展示的题目，可放宽条件后重试。</div>`}</div>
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
    const items = visibleQuestions(data.items);
    $("#review-meta").textContent = `待审核 ${data.total} 题（当前展示 ${items.length} 道非占位题）`;
    $("#review-list").innerHTML = items.map(item => `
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
  if (
    !validateRatioSet("四科", body.subject_ratios)
    || !validateRatioSet("题型", body.question_type_ratios)
    || !validateRatioSet("难度", body.difficulty_distribution)
  ) {
    $("#compose-state").className = "pill error";
    $("#compose-state").textContent = "比例未归一";
    return;
  }
  try {
    const payload = await api("/api/paper/compose-preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      allowFailure: true
    });
    const data = payload.data;
    if (!data) throw new Error(payload.msg || "组卷失败，后端未返回结果");
    const selectedItems = visibleQuestions(data.selected_items);
    const constraints = Array.isArray(data.constraint_report) ? data.constraint_report : [];
    const irtDistribution = Object.entries(data.irt_difficulty_distribution || {});
    const notes = Array.isArray(data.notes) ? data.notes : [];
    state.lastPaper = data;
    state.blindPapersLoaded = false;
    $("#compose-state").className = payload.success ? "pill success" : "pill warning";
    $("#compose-state").textContent = payload.success ? "完成" : "有冲突";
    $("#compose-result").innerHTML = `
      <div class="result-card">
        ${payload.success ? "" : `<div class="error-box">${escapeHtml(payload.msg || "组卷存在未满足约束")}</div>`}
        <div class="health-row"><span>试卷 ID</span><strong>${escapeHtml(data.paper_id)}</strong></div>
        <div class="health-row"><span>请求 / 实际题量</span><strong>${data.question_count_requested ?? "-"} / ${data.question_count_actual ?? selectedItems.length}</strong></div>
        <div class="health-row"><span>请求 / 实际得分</span><strong>${data.total_score_requested ?? "-"} / ${data.total_score_actual ?? "-"}</strong></div>
        <div class="health-row"><span>知识点覆盖</span><strong>${((data.coverage_rate || 0) * 100).toFixed(1)}%</strong></div>
        <div>${constraints.map(item => `
          <div class="constraint-row"><span>${escapeHtml(item.name)}</span><span>${escapeHtml(item.message)}</span><span class="pill ${item.passed ? "success" : "warning"}">${item.passed ? "通过" : "未满足"}</span></div>
        `).join("")}</div>
        ${irtDistribution.length ? `<h3>IRT 难度分布</h3>${irtDistribution.map(([key, value]) => `<div class="health-row"><span>${escapeHtml(key)}</span><strong>${value}</strong></div>`).join("")}` : ""}
        ${notes.length ? `<h3>组卷说明</h3><ul class="compact-list">${notes.map(note => `<li>${escapeHtml(note)}</li>`).join("")}</ul>` : ""}
        <div class="result-list">${selectedItems.slice(0, 10).map(item => `<article>${questionMeta(item)}<b>${escapeHtml(item.stem_preview || item.stem_text || "题干缺失")}</b></article>`).join("") || `<div class="empty-state">没有可展示的非占位题。</div>`}</div>
        ${selectedItems.length ? `<div class="question-actions export-actions">
          <button class="btn primary" type="button" data-export-paper="${escapeHtml(data.paper_id)}" data-export-format="docx" data-include-answers="true">下载 Word 含答案</button>
          <button class="btn" type="button" data-export-paper="${escapeHtml(data.paper_id)}" data-export-format="docx" data-include-answers="false">下载 Word 学生卷</button>
          <button class="btn" type="button" data-export-paper="${escapeHtml(data.paper_id)}" data-export-format="json" data-include-answers="true">下载 JSON</button>
        </div>` : ""}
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
    const data = payload.data;
    if (!data) throw new Error(payload.msg || "个性化组卷失败");
    const selectedItems = visibleQuestions(data.selected_items);
    state.lastPaper = data;
    state.blindPapersLoaded = false;
    $("#compose-state").className = payload.success ? "pill success" : "pill warning";
    $("#compose-state").textContent = payload.success ? `${selectedItems.length} 道` : "题目不足";
    $("#compose-result").innerHTML = `
      <div class="result-card">
        ${payload.success ? "" : `<div class="error-box">${escapeHtml(payload.msg || data.note || "题目不足")}</div>`}
        <div class="health-row"><span>个性化试卷</span><strong>${escapeHtml(data.paper_id)}</strong></div>
        <div class="health-row"><span>题量 / 得分</span><strong>${selectedItems.length} / ${data.total_score_actual ?? "-"}</strong></div>
        <div class="health-row"><span>知识点覆盖</span><strong>${((data.coverage_rate || 0) * 100).toFixed(0)}%</strong></div>
        <div class="result-list">${selectedItems.map(item => `<article>${questionMeta(item)}<b>${escapeHtml(item.stem_preview || item.stem_text || "题干缺失")}</b></article>`).join("") || `<div class="empty-state">没有可展示的非占位题。</div>`}</div>
        ${selectedItems.length ? `<div class="question-actions export-actions">
          <button class="btn primary" type="button" data-export-paper="${escapeHtml(data.paper_id)}" data-export-format="docx" data-include-answers="true">下载练习卷</button>
          <button class="btn" type="button" data-export-paper="${escapeHtml(data.paper_id)}" data-export-format="json" data-include-answers="true">下载 JSON</button>
        </div>` : ""}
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
  const button = event.target.closest("[data-export-paper]");
  if (!button) return;
  const params = new URLSearchParams({
    format: button.dataset.exportFormat,
    include_answers: button.dataset.includeAnswers,
    include_rubric: button.dataset.includeAnswers
  });
  try {
    button.disabled = true;
    const filename = await downloadFile(
      `/api/papers/${encodeURIComponent(button.dataset.exportPaper)}/export?${params}`,
      `408-paper.${button.dataset.exportFormat}`
    );
    toast(`已生成 ${filename}`);
    loadMetrics();
  } catch (error) {
    toast(error.message, true);
  } finally {
    button.disabled = false;
  }
});

async function loadGeneratedBankFacets() {
  const payload = await api("/api/generated-questions/facets");
  const data = payload.data;
  $("#generated-subject").innerHTML = `
    <option value="">全部科目</option>
    ${Object.keys(data.subjects).map(subject => `<option>${escapeHtml(subject)}</option>`).join("")}
  `;
  state.generatedFacetsLoaded = true;
}

function generatedBankMeta(item) {
  const seedMetadataPending = item.source_type === "seed";
  const difficulty = seedMetadataPending ? null : item.difficulty;
  const bloomLevel = seedMetadataPending ? null : item.bloom_level;
  return `
    <div class="meta">
      <span>${escapeHtml(item.subject)}</span>
      <span>${escapeHtml(item.question_type_label)}</span>
      <span>${escapeHtml(item.primary_kp_id)} ${escapeHtml(item.primary_kp_name)}</span>
      ${difficulty ? `<span>${escapeHtml(difficulty)}</span>` : `<span class="warn">难度未标注</span>`}
      ${bloomLevel ? `<span>Bloom ${escapeHtml(bloomLevel)}</span>` : `<span class="warn">Bloom 未标注</span>`}
      ${item.misconception_tag ? `<span>${escapeHtml(item.misconception_tag)}</span>` : ""}
      <span class="${item.validation_status === "passed" ? "good" : "warn"}">验证 ${escapeHtml(item.validation_status)}</span>
      <span>${escapeHtml(item.source_type)}</span>
      ${item.is_placeholder ? `<span class="warn">占位题</span>` : ""}
    </div>
  `;
}

function renderGeneratedBankDetail(item) {
  const options = Array.isArray(item.options) ? item.options : [];
  return `
    <pre>${escapeHtml(item.stem_text)}</pre>
    <div class="options-grid">
      ${options.map(option => `
        <div class="option-box"><b>${escapeHtml(option.label)}.</b> ${escapeHtml(option.text)}</div>
      `).join("")}
    </div>
    <p><b>答案：</b>${escapeHtml(item.answer)}</p>
    <p><b>解析：</b>${escapeHtml(item.analysis)}</p>
  `;
}

async function toggleGeneratedBankDetail(button) {
  const card = button.closest(".question-item");
  const panel = $(".detail-panel", card);
  const willOpen = panel.hidden;
  panel.hidden = !willOpen;
  button.textContent = willOpen ? "收起详情" : "查看详情";
  if (!willOpen || panel.dataset.loaded === "true") return;
  const payload = await api(`/api/generated-questions/${encodeURIComponent(button.dataset.generatedDetail)}`);
  panel.innerHTML = renderGeneratedBankDetail(payload.data);
  panel.dataset.loaded = "true";
}

async function loadGeneratedBank(page = 1) {
  state.generatedPage = page;
  const params = new URLSearchParams({ page, page_size: 20 });
  const mapping = [
    ["generated-search", "search"],
    ["generated-subject", "subject"],
    ["generated-status", "validation_status"],
    ["generated-source", "source_type"]
  ];
  for (const [id, key] of mapping) {
    const value = $(`#${id}`).value.trim();
    if (value) params.set(key, value);
  }
  const scope = $("#generated-scope").value;
  if (scope === "all") params.set("include_fallback", "true");
  if (scope === "placeholder") params.set("is_placeholder", "true");
  const payload = await api(`/api/generated-questions?${params}`);
  const data = payload.data;
  const items = visibleQuestions(data.items);
  const source = data.stats.source_distribution || {};
  const validation = data.stats.validation_distribution || {};
  $("#generated-bank-stats").innerHTML = [
    ["当前结果", items.length, `当前页已过滤占位题`],
    ["验证通过", validation.passed || 0, "当前筛选范围"],
    ["KG-RAG 生成", source.kg_rag_generated || 0, "含规则回退另计"],
    ["种子题", source.seed || 0, "冻结种子"]
  ].map(([label, value, note]) => `
    <article class="stat"><span>${label}</span><strong>${value}</strong><small>${note}</small></article>
  `).join("");
  $("#generated-bank-meta").textContent = `共 ${data.total} 题 · 第 ${data.page}/${Math.max(data.pages, 1)} 页`;
  $("#generated-page-label").textContent = `${data.page} / ${Math.max(data.pages, 1)}`;
  $("#generated-prev").disabled = data.page <= 1;
  $("#generated-next").disabled = data.page >= data.pages;
  $("#generated-bank-list").innerHTML = items.length ? items.map(item => `
    <article class="question-item">
      ${generatedBankMeta(item)}
      <h3>${escapeHtml(item.stem_preview)}</h3>
      <div class="question-actions">
        <button class="btn small" type="button" data-generated-detail="${escapeHtml(item.question_id)}">查看详情</button>
      </div>
      <div class="detail-panel" hidden></div>
    </article>
  `).join("") : `<div class="empty-state">当前筛选条件没有题目。</div>`;
}

async function loadGeneratedBankPage() {
  try {
    if (!state.generatedFacetsLoaded) await loadGeneratedBankFacets();
    await loadGeneratedBank(1);
  } catch (error) {
    $("#generated-bank-list").innerHTML = `<div class="error-box">${escapeHtml(error.message)}</div>`;
  }
}

document.addEventListener("click", async event => {
  const button = event.target.closest("[data-generated-detail]");
  if (!button) return;
  try {
    await toggleGeneratedBankDetail(button);
  } catch (error) {
    toast(error.message, true);
  }
});

$("#generated-bank-filters").addEventListener("submit", event => {
  event.preventDefault();
  loadGeneratedBank(1).catch(error => toast(error.message, true));
});
$("#generated-prev").addEventListener("click", () => loadGeneratedBank(state.generatedPage - 1).catch(error => toast(error.message, true)));
$("#generated-next").addEventListener("click", () => loadGeneratedBank(state.generatedPage + 1).catch(error => toast(error.message, true)));
$("#refresh-generated-bank").addEventListener("click", loadGeneratedBankPage);

async function loadBlindPapers() {
  const payload = await api("/api/papers?limit=100");
  const papers = payload.data || [];
  $("#blind-paper").innerHTML = papers.length
    ? papers.map(paper => `<option value="${escapeHtml(paper.paper_id)}">${escapeHtml(paper.title)} · ${escapeHtml(paper.created_at)}</option>`).join("")
    : `<option value="">请先在组卷页面生成一套试卷</option>`;
  state.blindPapersLoaded = true;
}

async function loadBlindSummary() {
  const payload = await api("/api/reviews/blind/summary");
  const data = payload.data;
  $("#blind-state").className = data.total ? "pill success" : "pill";
  $("#blind-state").textContent = data.total ? `${data.total} 份盲评` : "暂无盲评";
  const value = score => score == null ? "N/A" : Number(score).toFixed(2);
  $("#blind-summary").innerHTML = `
    <div class="health-row"><span>有效样本</span><strong>${data.total}</strong></div>
    <div class="health-row"><span>整卷接受度</span><strong>${value(data.mean_overall_acceptance)} / 5</strong></div>
    <div class="health-row"><span>题意清晰度</span><strong>${value(data.mean_clarity)} / 5</strong></div>
    <div class="health-row"><span>难度适配</span><strong>${value(data.mean_difficulty_fit)} / 5</strong></div>
    <div class="health-row"><span>题目质量</span><strong>${value(data.mean_item_quality)} / 5</strong></div>
    <div class="health-row"><span>结构相似度</span><strong>${value(data.mean_structure_similarity)} / 5</strong></div>
    <h3>处理建议分布</h3>
    ${Object.entries(data.recommendation_distribution || {}).map(([key, count]) => {
      const label = { accept: "直接接受", revise: "修改后接受", reject: "暂不使用" }[key] || key;
      return `<div class="health-row"><span>${escapeHtml(label)}</span><strong>${count}</strong></div>`;
    }).join("") || `<div class="empty-state">提交第一份盲评后显示分布。</div>`}
  `;
}

async function loadBlindPage() {
  $("#blind-state").className = "pill warning";
  $("#blind-state").textContent = "加载中";
  try {
    if (!state.blindPapersLoaded) await loadBlindPapers();
    await loadBlindSummary();
  } catch (error) {
    $("#blind-state").className = "pill error";
    $("#blind-state").textContent = "加载失败";
    $("#blind-summary").innerHTML = `<div class="error-box">${escapeHtml(error.message)}</div>`;
  }
}

$("#blind-form").addEventListener("submit", async event => {
  event.preventDefault();
  const paperId = $("#blind-paper").value;
  if (!paperId) {
    toast("请先生成一套可评阅试卷", true);
    return;
  }
  const body = {
    paper_id: paperId,
    reviewer_alias: $("#blind-alias").value.trim(),
    familiarity: $("#blind-familiarity").value,
    structure_similarity: Number($("#blind-structure").value),
    clarity: Number($("#blind-clarity").value),
    difficulty_fit: Number($("#blind-difficulty-fit").value),
    item_quality: Number($("#blind-quality").value),
    overall_acceptance: Number($("#blind-acceptance").value),
    recommendation: $("#blind-recommendation").value,
    comment: $("#blind-comment").value.trim() || null
  };
  try {
    await api("/api/reviews/blind", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    });
    toast("匿名盲评已保存");
    $("#blind-comment").value = "";
    await loadBlindSummary();
    loadMetrics();
  } catch (error) {
    toast(error.message, true);
  }
});

$("#refresh-blind").addEventListener("click", loadBlindPage);

$("#prewarm-cache").addEventListener("click", async event => {
  const button = event.currentTarget;
  try {
    button.disabled = true;
    button.textContent = "预热中…";
    const payload = await api("/api/cache/prewarm", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ limit: 10 })
    });
    toast(payload.msg);
  } catch (error) {
    toast(error.message, true);
  } finally {
    button.disabled = false;
    button.textContent = "预热缓存";
  }
});

$("#export-stage4-metrics").addEventListener("click", async () => {
  try {
    if (!state.metricsSnapshot) await loadMetrics();
    if (!state.metricsSnapshot) throw new Error("指标尚未加载成功，无法导出阶段实验表");
    downloadCsv("stage4-experiment-results.csv", buildStage4Rows(state.metricsSnapshot));
    toast("已生成 stage4-experiment-results.csv");
  } catch (error) {
    toast(error.message, true);
  }
});

async function fetchUsableQuestionRows() {
  const rows = [];
  let page = 1;
  let pages = 1;
  let total = 0;
  while (page <= pages && page <= 10) {
    const params = new URLSearchParams({
      page: String(page),
      page_size: "100",
      include_fallback: "false"
    });
    const payload = await api(`/api/generated-questions?${params}`);
    const data = payload.data;
    rows.push(...(data.items || []));
    total = Number(data.total || rows.length);
    pages = Number(data.pages || 1);
    page += 1;
  }
  return { rows, total };
}

function downloadCsv(filename, rows) {
  const quote = value => {
    const text = String(value ?? "");
    return /[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
  };
  const csv = `\uFEFF${rows.map(row => row.map(quote).join(",")).join("\n")}\n`;
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

function buildStage4Rows(snapshot) {
  const { data, experiment, availableCount, usableCoverage, totalKnowledgePoints } = snapshot;
  const passRate = experiment.overall?.pass_rate ?? data.validation_pass_rate;
  const statusAtLeast = (value, target) => value == null
    ? "pending"
    : Number(value) >= target ? "pass" : "review";
  return [
    ["indicator_id", "indicator", "value", "target", "status", "source"],
    ["BASE-01", "接口/验证基线题量", data.total_questions, "300", "pass", "/api/metrics/questions/summary"],
    ["BASE-02", "前端可用题量", availableCount, "184", "pass", "/api/generated-questions"],
    ["BASE-03", "占位回退题量", data.placeholder_count || 0, "116", "pass", "/api/metrics/questions/summary"],
    ["QUAL-01", "全量验证通过率", passRate, ">=0.90", statusAtLeast(passRate, 0.90), "/api/metrics/experiment"],
    ["DATA-01", "300 题知识点覆盖", data.knowledge_point_coverage, totalKnowledgePoints, statusAtLeast(data.knowledge_point_coverage / totalKnowledgePoints, 1), "/api/metrics/questions/summary"],
    ["DATA-02", "184 道可用题知识点覆盖", usableCoverage, totalKnowledgePoints, statusAtLeast(usableCoverage / totalKnowledgePoints, 0.90), "/api/generated-questions"],
    ["QUAL-02", "Warning", data.warning_count || 0, "0", (data.warning_count || 0) === 0 ? "pass" : "review", "/api/metrics/questions/summary"],
    ["QUAL-03", "Notice（不计失败）", data.notice_count || 0, "仅记录", "recorded", "/api/metrics/questions/summary"],
    ["GEN-01", "生成请求成功率", data.generation_request_success_rate, ">=0.90", statusAtLeast(data.generation_request_success_rate, 0.90), "/api/metrics/questions/summary"]
  ];
}

function renderGeneratedQuestionMetrics(snapshot) {
  const { data, availableCount, usableCoverage, totalKnowledgePoints } = snapshot;
  const unclassified = data.unclassified_counts || {};
  $("#generated-metric-summary").innerHTML = `
    <div class="health-row"><span>300 题接口基线</span><strong>${data.total_questions} 题</strong></div>
    <div class="health-row"><span>184 道可用口径</span><strong>${availableCount} 题</strong></div>
    <div class="health-row"><span>生成题 / 种子题</span><strong>${data.generated_questions} / ${data.seed_questions}</strong></div>
    <div class="health-row"><span>验证通过率</span><strong>${(data.validation_pass_rate * 100).toFixed(1)}%</strong></div>
    <div class="health-row"><span>300 题知识点覆盖</span><strong>${data.knowledge_point_coverage} / ${totalKnowledgePoints}</strong></div>
    <div class="health-row"><span>184 题知识点覆盖</span><strong>${usableCoverage} / ${totalKnowledgePoints}</strong></div>
    <div class="health-row"><span>Warning（计问题率）</span><strong>${data.warning_count || 0}</strong></div>
    <div class="health-row"><span>Notice（不计失败）</span><strong>${data.notice_count || 0}</strong></div>
    <div class="health-row"><span>占位题</span><strong>${data.placeholder_count || 0}</strong></div>
    <div class="health-row"><span>生成请求成功率</span><strong>${(data.generation_request_success_rate * 100).toFixed(1)}%</strong></div>
    <div class="health-row"><span>解析长度 平均 / 最短 / 最长</span><strong>${data.avg_analysis_length} / ${data.min_analysis_length} / ${data.max_analysis_length}</strong></div>
    <div class="health-row"><span>未标注</span><strong>难度 ${unclassified.difficulty || 0} · Bloom ${unclassified.bloom || 0}</strong></div>
  `;
  const distribution = (title, object) => `
    <h3>${title}</h3>
    ${Object.entries(object || {}).map(([key, value]) => `
      <div class="health-row"><span>${escapeHtml(key)}</span><strong>${value}</strong></div>
    `).join("") || '<div class="empty-state">暂无数据</div>'}
  `;
  $("#generated-metric-distributions").innerHTML = [
    `<p class="empty-state">以下分布统计完整 300 题接口基线，不随后端默认的 184 过滤而变化。</p>`,
    distribution("难度", data.difficulty_distribution),
    distribution("学科", data.subject_distribution),
    distribution("Bloom", data.bloom_distribution),
    distribution("答案", data.answer_distribution),
    distribution("生成来源", data.source_distribution),
    `<details><summary>每个知识点题量</summary>${
      (data.knowledge_point_counts || []).map(item => `
        <div class="health-row"><span>${escapeHtml(item.primary_kp_id)}</span><strong>${item.count}</strong></div>
      `).join("") || '<div class="empty-state">暂无知识点统计</div>'
    }</details>`
  ].join("");
}

async function loadMetrics() {
  try {
    const dashboardRequest = api("/api/metrics/dashboard")
      .then(payload => payload.data)
      .catch(() => null);
    const [summaryPayload, experimentPayload, usableBank, dashboard] = await Promise.all([
      api("/api/metrics/questions/summary"),
      api("/api/metrics/experiment"),
      fetchUsableQuestionRows(),
      dashboardRequest
    ]);
    const data = summaryPayload.data;
    const experiment = experimentPayload.data;
    const totalKnowledgePoints = (data.knowledge_point_counts || []).length
      || Number(data.knowledge_point_coverage || 110);
    const usableKnowledgePoints = new Set(
      usableBank.rows
        .map(item => item.primary_kp_id)
        .filter(Boolean)
    );
    const snapshot = {
      data,
      experiment,
      dashboard,
      usableRows: usableBank.rows,
      availableCount: usableBank.total || usableBank.rows.length,
      usableCoverage: usableKnowledgePoints.size,
      totalKnowledgePoints
    };
    state.metricsSnapshot = snapshot;
    renderGeneratedQuestionMetrics(snapshot);

    const percent = value => value == null ? "N/A" : `${(value * 100).toFixed(1)}%`;
    const passRate = experiment.overall?.pass_rate ?? data.validation_pass_rate;
    $("#metrics-stats").innerHTML = [
      ["接口基线", data.total_questions, "300 题参与验证与统计"],
      ["前端可用题", snapshot.availableCount, "默认排除 116 道占位题"],
      ["验证通过率", percent(passRate), `${experiment.overall?.passed ?? 0} / ${experiment.overall?.total ?? data.total_questions} 题`],
      ["184 题知识点覆盖", `${snapshot.usableCoverage} / ${totalKnowledgePoints}`, "300 题口径为 110 / 110"]
    ].map(([label, value, note]) => `
      <article class="stat"><span>${label}</span><strong>${value}</strong><small>${note}</small></article>
    `).join("");
    const distributionRows = object => Object.entries(object || {})
      .map(([key, value]) => `<div class="health-row"><span>${escapeHtml(key)}</span><strong>${value}</strong></div>`)
      .join("");

    $("#metrics-quality").innerHTML = `
      <div class="health-row"><span>300 题接口基线</span><strong>${data.total_questions} 题</strong></div>
      <div class="health-row"><span>184 道可用题</span><strong>${snapshot.availableCount} 题</strong></div>
      <div class="health-row"><span>占位回退题</span><strong>${data.placeholder_count || 0} 题</strong></div>
      <div class="health-row"><span>300 题知识点覆盖</span><strong>${data.knowledge_point_coverage} / ${totalKnowledgePoints}</strong></div>
      <div class="health-row"><span>184 题知识点覆盖</span><strong>${snapshot.usableCoverage} / ${totalKnowledgePoints}</strong></div>
      <div class="health-row"><span>验证通过率</span><strong>${percent(passRate)}</strong></div>
      <div class="health-row"><span>Warning（计问题率）</span><strong>${data.warning_count || 0}</strong></div>
      <div class="health-row"><span>Notice（不计失败）</span><strong>${data.notice_count || 0}</strong></div>
      <div class="health-row"><span>生成请求成功率</span><strong>${percent(data.generation_request_success_rate)}</strong></div>
      <div class="health-row"><span>质量报告累计</span><strong>${dashboard?.quality_report_total ?? "N/A"}</strong></div>
      <div class="health-row"><span>综合置信度均值</span><strong>${dashboard?.mean_combined_confidence ?? "N/A"}</strong></div>
      <div class="health-row"><span>种子题难度 / Bloom</span><strong>待 HJY 确认，界面暂按 unlabeled 展示</strong></div>
      <h3>质量状态分布</h3>${distributionRows(dashboard?.quality_status_distribution)}
      <h3>失败分类累计</h3>${distributionRows(dashboard?.fail_category_distribution)}
    `;

    $("#metrics-paper-state").className = "pill success";
    $("#metrics-paper-state").textContent = "300 / 184";
    $("#metrics-paper").innerHTML = `
      <div class="health-row"><span>300 题接口 / 验证覆盖</span><strong>${experiment.knowledge_coverage?.covered ?? data.knowledge_point_coverage} / ${totalKnowledgePoints}</strong></div>
      <div class="health-row"><span>184 题可用覆盖</span><strong>${snapshot.usableCoverage} / ${totalKnowledgePoints}</strong></div>
      <div class="health-row"><span>验证结果</span><strong>${experiment.overall?.passed ?? 0} 通过 / ${experiment.overall?.total ?? data.total_questions} 总计</strong></div>
      <div class="health-row"><span>来源口径</span><strong>300 为接口基线，184 为对外可用题</strong></div>
      <div class="health-row"><span>已组卷总数</span><strong>${dashboard?.composed_paper_total ?? "N/A"} 套</strong></div>
      <div class="health-row"><span>最近试卷</span><strong>${escapeHtml(dashboard?.latest_paper?.title || "暂无")}</strong></div>
      <div class="health-row"><span>最近试卷 ID</span><strong>${escapeHtml(dashboard?.latest_paper?.paper_id || "暂无")}</strong></div>
      <div class="health-row"><span>最近试卷题量 / 得分</span><strong>${dashboard?.latest_paper ? `${dashboard.latest_paper.question_count} / ${dashboard.latest_paper.total_score}` : "N/A"}</strong></div>
      <h3>题目来源</h3>${distributionRows(data.source_distribution)}
      <h3>难度（300 题）</h3>${distributionRows(data.difficulty_distribution)}
      <h3>题型（300 题）</h3>${distributionRows(data.question_type_distribution)}
    `;
  } catch (error) {
    state.metricsSnapshot = null;
    const errorBox = `<div class="error-box">${escapeHtml(error.message)}</div>`;
    $("#metrics-stats").innerHTML = errorBox;
    $("#metrics-paper").innerHTML = errorBox;
    $("#metrics-quality").innerHTML = errorBox;
    $("#generated-metric-summary").innerHTML = errorBox;
    $("#generated-metric-distributions").innerHTML = errorBox;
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
