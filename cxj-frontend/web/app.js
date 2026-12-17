const FLOW_STORAGE_KEY = "sample2exam.mvp.flow.v5";
const FLOW_MOCK = new URLSearchParams(location.search).get("mockFlow") === "1";
const FLOW_MOCK_REVIEW_KEY = "sample2exam.mvp.mock.review.v5";
const FLOW_MOCK_ANALYSIS_KEY = "sample2exam.mvp.mock.analysis.v5";
const EMPTY_FLOW = {
  upload_id: "",
  analysis_id: "",
  selected_kp_ids: [],
  selected_single_kp_ids: [],
  selected_comprehensive_kp_ids: [],
  job_id: "",
  job_ids: [],
  single_job_id: "",
  comprehensive_job_id: "",
  paper_id: ""
};

function loadPersistedFlow() {
  try {
    const parsed = JSON.parse(localStorage.getItem(FLOW_STORAGE_KEY) || "{}");
    return {
      upload_id: String(parsed.upload_id || ""),
      analysis_id: String(parsed.analysis_id || ""),
      selected_kp_ids: Array.isArray(parsed.selected_kp_ids)
        ? parsed.selected_kp_ids.filter(Boolean)
        : [],
      selected_single_kp_ids: Array.isArray(parsed.selected_single_kp_ids)
        ? parsed.selected_single_kp_ids.filter(Boolean)
        : [],
      selected_comprehensive_kp_ids: Array.isArray(parsed.selected_comprehensive_kp_ids)
        ? parsed.selected_comprehensive_kp_ids.filter(Boolean)
        : [],
      job_id: String(parsed.job_id || ""),
      job_ids: Array.isArray(parsed.job_ids) ? parsed.job_ids.filter(Boolean) : [],
      single_job_id: String(parsed.single_job_id || ""),
      comprehensive_job_id: String(parsed.comprehensive_job_id || ""),
      paper_id: String(parsed.paper_id || "")
    };
  } catch {
    return { ...EMPTY_FLOW, selected_kp_ids: [] };
  }
}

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
  metricsSnapshot: null,
  flow: loadPersistedFlow(),
  analysis: null,
  currentBatch: null,
  mockFixtures: {}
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

function saveFlow(patch = {}) {
  const nextSingle = Array.isArray(patch.selected_single_kp_ids)
    ? patch.selected_single_kp_ids.filter(Boolean)
    : state.flow.selected_single_kp_ids || [];
  const nextComprehensive = Array.isArray(patch.selected_comprehensive_kp_ids)
    ? patch.selected_comprehensive_kp_ids.filter(Boolean)
    : state.flow.selected_comprehensive_kp_ids || [];
  const nextJobIds = Array.isArray(patch.job_ids)
    ? patch.job_ids.filter(Boolean)
    : state.flow.job_ids || [];
  state.flow = {
    ...state.flow,
    ...patch,
    selected_single_kp_ids: nextSingle,
    selected_comprehensive_kp_ids: nextComprehensive,
    selected_kp_ids: Array.isArray(patch.selected_kp_ids)
      ? patch.selected_kp_ids.filter(Boolean)
      : [...new Set([...nextSingle, ...nextComprehensive])]
    ,
    job_ids: nextJobIds,
    single_job_id: String(patch.single_job_id ?? state.flow.single_job_id ?? ""),
    comprehensive_job_id: String(patch.comprehensive_job_id ?? state.flow.comprehensive_job_id ?? "")
  };
  localStorage.setItem(FLOW_STORAGE_KEY, JSON.stringify(state.flow));
  renderFlowStatus();
}

function renderFlowStatus() {
  const el = $("#flow-status");
  if (!el) return;
  const flow = state.flow;
  let label = "流程未开始";
  if (flow.paper_id) label = `流程完成 · ${flow.paper_id}`;
  else if (flow.job_id) label = `当前批次 · ${flow.job_id}`;
  else if (flow.analysis_id) label = `分析完成 · ${flow.analysis_id}`;
  else if (flow.upload_id) label = `已上传 · ${flow.upload_id}`;
  el.textContent = FLOW_MOCK ? `Mock · ${label}` : label;
  el.className = `pill ${flow.paper_id ? "success" : flow.upload_id ? "warning" : ""}`;
}

function resetFlowState() {
  state.flow = {
    ...EMPTY_FLOW,
    selected_kp_ids: [],
    selected_single_kp_ids: [],
    selected_comprehensive_kp_ids: []
  };
  state.analysis = null;
  state.currentBatch = null;
  localStorage.removeItem(FLOW_STORAGE_KEY);
  localStorage.removeItem(FLOW_MOCK_REVIEW_KEY);
  localStorage.removeItem(FLOW_MOCK_ANALYSIS_KEY);
  renderFlowStatus();
  showPage("upload");
}

function cloneData(value) {
  return JSON.parse(JSON.stringify(value));
}

async function loadMockFixture(name) {
  if (!state.mockFixtures[name]) {
    const response = await fetch(`/app/mock/mvp_flow_v5/${name}.json`, { cache: "no-store" });
    if (!response.ok) throw new Error(`Mock 数据加载失败：${name}`);
    state.mockFixtures[name] = await response.json();
  }
  return cloneData(state.mockFixtures[name]);
}

function readMockReviewDecisions() {
  try {
    return JSON.parse(localStorage.getItem(FLOW_MOCK_REVIEW_KEY) || "{}");
  } catch {
    return {};
  }
}

async function mockFlowApi(path, options = {}) {
  if (!FLOW_MOCK) return null;
  const method = String(options.method || "GET").toUpperCase();
  const body = typeof options.body === "string" ? JSON.parse(options.body) : {};

  if (method === "POST" && path === "/api/exams/upload") {
    return loadMockFixture("upload_success");
  }
  let match = path.match(/^\/api\/exams\/([^/]+)\/analyze$/);
  if (method === "POST" && match) {
    localStorage.setItem(FLOW_MOCK_ANALYSIS_KEY, match[1]);
    return loadMockFixture("sample_analysis_success");
  }
  match = path.match(/^\/api\/exams\/([^/]+)\/analysis$/);
  if (method === "GET" && match) {
    if (localStorage.getItem(FLOW_MOCK_ANALYSIS_KEY) === match[1]) {
      return loadMockFixture("sample_analysis_success");
    }
    return { success: false, data: null, msg: "样例卷尚未分析", confidence: 0 };
  }
  if (method === "POST" && path === "/api/generation/request") {
    const generation = await loadMockFixture("generation_request_success");
    const batch = await loadMockFixture("generation_batch_questions");
    generation.data.items = batch.items;
    return generation;
  }
  match = path.match(/^\/api\/generation\/([^/]+)\/review$/);
  if (method === "POST" && match) {
    const decisions = readMockReviewDecisions();
    decisions[body.question_id] = body.decision;
    localStorage.setItem(FLOW_MOCK_REVIEW_KEY, JSON.stringify(decisions));
    return {
      success: true,
      data: {
        review_id: `review-mock-${body.question_id}`,
        job_id: match[1],
        question_id: body.question_id,
        decision: body.decision,
        reviewer: body.reviewer || "陈星洁"
      },
      msg: "审核结果已保存",
      confidence: 1.0
    };
  }
  match = path.match(/^\/api\/generation\/([^/]+)$/);
  if (method === "GET" && match) {
    const fixture = await loadMockFixture("generation_batch_questions");
    const decisions = readMockReviewDecisions();
    fixture.items = fixture.items.map(item => ({
      ...item,
      review_status: decisions[item.question_id] === "approve"
        ? "approved"
        : decisions[item.question_id] === "reject"
          ? "rejected"
          : "pending_review"
    }));
    fixture.job_id = match[1];
    return { success: true, data: fixture, msg: "ok", confidence: 0.9 };
  }
  if (method === "POST" && path === "/api/papers/personalized-preview") {
    const fixture = await loadMockFixture("generation_batch_questions");
    const decisions = readMockReviewDecisions();
    const approved = fixture.items
      .filter(item => decisions[item.question_id] === "approve")
      .map(item => ({ ...item, stem_preview: item.stem_text }));
    const preview = await loadMockFixture("personalized_preview_success");
    preview.data.paper_id = `paper-mock-${Date.now()}`;
    preview.data.paper_title = body.paper_title || preview.data.paper_title;
    preview.data.question_count_requested = Number(body.question_count || approved.length);
    preview.data.question_count_actual = approved.length;
    preview.data.total_score_requested = Number(body.total_score || approved.length * 2);
    preview.data.total_score_actual = approved.length * 2;
    preview.data.selected_items = approved;
    preview.data.constraint_report = [
      { name: "题量", expected: Number(body.question_count || approved.length), actual: approved.length, passed: true, message: "使用当前批次 approved 题" },
      { name: "只使用 approved 题", expected: true, actual: true, passed: true, message: "rejected 题不会进入试卷" }
    ];
    return preview;
  }
  return null;
}

async function api(path, options = {}) {
  const mockPayload = await mockFlowApi(path, options);
  if (mockPayload) return mockPayload;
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
  if (FLOW_MOCK && path.startsWith("/api/papers/")) {
    const url = new URL(path, location.origin);
    const format = url.searchParams.get("format") || "docx";
    if (format !== "json") {
      throw new Error("Mock 模式不生成真实 DOCX，请切回真实后端验证 Word 导出");
    }
    const batch = await loadMockFixture("generation_batch_questions");
    const decisions = readMockReviewDecisions();
    const approved = batch.items.filter(item => decisions[item.question_id] === "approve");
    const content = JSON.stringify({
      paper: { paper_id: state.flow.paper_id, title: $("#flow-paper-title")?.value || state.flow.paper_id },
      questions: approved.map(item => ({
        question_id: item.question_id,
        stem: item.stem_text,
        options: item.options
      })),
      answers: approved.map(item => ({
        question_id: item.question_id,
        answer: item.answer,
        explanation: item.explanation_text
      }))
    }, null, 2);
    const blob = new Blob([content], { type: "application/json;charset=utf-8" });
    const downloadUrl = URL.createObjectURL(blob);
    const filename = `${state.flow.paper_id || "mock-paper"}.json`;
    const link = document.createElement("a");
    link.href = downloadUrl;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(downloadUrl);
    return filename;
  }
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
  if (pageId === "upload") renderUploadFlowState();
  if (pageId === "analysis") loadAnalysisPage();
  if (pageId === "generate") renderGenerationContext();
  if (pageId === "review") loadPendingReviews();
  if (pageId === "compose") loadFlowComposePage();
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
    await api("/health");
    $("#api-status").className = "pill success";
    $("#api-status").textContent = "后端已连接";
  } catch (error) {
    $("#api-status").className = "pill error";
    $("#api-status").textContent = "后端连接失败";
    toast(error.message, true);
  }
}

async function loadFacets() {
  const payload = await api("/api/questions/facets?mvp_only=true");
  state.facets = payload.data;
  const subjects = Object.keys(state.facets.subjects);
  const genSubject = $("#gen-subject");
  if (genSubject) {
    genSubject.insertAdjacentHTML(
      "beforeend",
      subjects.map(value => `<option>${escapeHtml(value)}</option>`).join("")
    );
  }
  const misconceptionOptions = $("#misconception-options");
  if (misconceptionOptions) {
    misconceptionOptions.innerHTML = (state.facets.misconception_tags || [])
      .map(tag => `<option value="${escapeHtml(tag.tag_id)}">${escapeHtml(tag.tag_name)}</option>`)
      .join("");
  }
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

function flowQuestionMeta(item, showReviewStatus = false) {
  const typeLabel = {
    single_choice: "单选题",
    multiple_choice: "单选题",
    short_answer: "综合应用题",
    programming: "综合应用题"
  }[item.question_type] || item.question_type || "单选题";
  const kpLabel = [item.primary_kp_id, item.primary_kp_name].filter(Boolean).join(" ");
  const reviewLabel = {
    approved: "已通过",
    rejected: "已拒绝",
    pending: "待审核",
    pending_review: "待审核"
  }[item.review_status] || "待审核";
  return `
    <div class="meta">
      <span>${escapeHtml(typeLabel)}</span>
      ${kpLabel ? `<span>${escapeHtml(kpLabel)}</span>` : ""}
      ${item.difficulty ? `<span>${escapeHtml(item.difficulty)}</span>` : ""}
      ${item.bloom_level ? `<span>Bloom ${escapeHtml(item.bloom_level)}</span>` : ""}
      ${showReviewStatus ? `<span class="${item.review_status === "approved" ? "good" : item.review_status === "rejected" ? "warn" : ""}">${reviewLabel}</span>` : ""}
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

$("#question-filters")?.addEventListener("submit", event => {
  event.preventDefault();
  loadQuestions(1).catch(error => toast(error.message, true));
});
$("#prev-page")?.addEventListener("click", () => loadQuestions(state.page - 1).catch(error => toast(error.message, true)));
$("#next-page")?.addEventListener("click", () => loadQuestions(state.page + 1).catch(error => toast(error.message, true)));
$("#refresh-questions")?.addEventListener("click", () => loadQuestions(1).catch(error => toast(error.message, true)));

function renderUploadFlowState() {
  const uploadId = state.flow.upload_id;
  if (!uploadId) {
    $("#upload-state").className = "pill";
    $("#upload-state").textContent = "等待文件";
    $("#upload-result").innerHTML = `<div class="empty-state">上传后显示上传编号和下一步入口。</div>`;
    return;
  }
  $("#upload-state").className = "pill success";
  $("#upload-state").textContent = "已上传";
  $("#upload-result").innerHTML = `
    <div class="result-card">
      <div class="health-row"><span>上传编号</span><strong>${escapeHtml(uploadId)}</strong></div>
      <div class="empty-state">样例卷已保存，可以进入样卷分析。</div>
      <div class="question-actions">
        <button class="btn primary" type="button" data-go="analysis">进入样卷分析</button>
      </div>
    </div>
  `;
}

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
    saveFlow({
      upload_id: data.upload_id || "",
      analysis_id: "",
      selected_kp_ids: [],
      selected_single_kp_ids: [],
      selected_comprehensive_kp_ids: [],
    job_ids: [],
    single_job_id: "",
    comprehensive_job_id: "",
      job_id: "",
      paper_id: ""
    });
    state.analysis = null;
    state.currentBatch = null;
    $("#upload-state").className = "pill success";
    $("#upload-state").textContent = "已保存";
    $("#upload-result").innerHTML = `
      <div class="health-row"><span>原文件</span><strong>${escapeHtml(data.original_name)}</strong></div>
      <div class="health-row"><span>大小</span><strong>${(data.size_bytes / 1024).toFixed(1)} KB</strong></div>
      <div class="health-row"><span>上传 ID</span><strong>${escapeHtml(data.upload_id)}</strong></div>
      <div class="empty-state">${escapeHtml(data.message || "文件已保存")}</div>
      <div class="question-actions">
        <button class="btn primary" type="button" data-go="analysis">进入样卷分析</button>
      </div>
    `;
    toast("文件已保存到本地运行目录");
  } catch (error) {
    $("#upload-state").className = "pill error";
    $("#upload-state").textContent = "上传失败";
    $("#upload-result").innerHTML = `<div class="error-box">${escapeHtml(error.message)}</div>`;
  }
});

function renderDistributionBlock(title, values, labels = {}) {
  const rows = Object.entries(values || {});
  return `
    <h3>${escapeHtml(title)}</h3>
    ${rows.map(([key, value]) => `
      <div class="health-row"><span>${escapeHtml(labels[key] || key)}</span><strong>${escapeHtml(value)}</strong></div>
    `).join("") || `<div class="empty-state">暂无${escapeHtml(title)}数据</div>`}
  `;
}

function updateAnalysisSelection() {
  const selectedSingle = $$("#analysis-result [data-single-kp-candidate]:checked").map(input => input.value);
  const selectedComprehensive = $$("#analysis-result [data-comprehensive-kp-candidate]:checked").map(input => input.value);
  saveFlow({
    selected_single_kp_ids: selectedSingle,
    selected_comprehensive_kp_ids: selectedComprehensive,
    selected_kp_ids: [...new Set([...selectedSingle, ...selectedComprehensive])],
    job_id: "",
    paper_id: ""
  });
  $("#analysis-to-generate").disabled =
    (selectedSingle.length === 0 && selectedComprehensive.length === 0) ||
    !state.flow.analysis_id;
}

function renderAnalysisData(data) {
  state.analysis = data;
  const candidatesByType = data.kp_candidates_by_type || {};
  const fallbackCandidates = Array.isArray(data.kp_candidates) ? data.kp_candidates : [];
  const singleCandidates = Array.isArray(candidatesByType.single_choice)
    ? candidatesByType.single_choice
    : fallbackCandidates;
  const comprehensiveCandidates = Array.isArray(candidatesByType.short_answer)
    ? candidatesByType.short_answer
    : [];
  const selectedSingle = new Set(state.flow.selected_single_kp_ids || []);
  const selectedComprehensive = new Set(state.flow.selected_comprehensive_kp_ids || []);
  const validSingle = singleCandidates.filter(item => selectedSingle.has(item.kp_id)).map(item => item.kp_id);
  const validComprehensive = comprehensiveCandidates.filter(item => selectedComprehensive.has(item.kp_id)).map(item => item.kp_id);
  if (
    validSingle.length !== (state.flow.selected_single_kp_ids || []).length ||
    validComprehensive.length !== (state.flow.selected_comprehensive_kp_ids || []).length
  ) {
    saveFlow({
      selected_single_kp_ids: validSingle,
      selected_comprehensive_kp_ids: validComprehensive,
      selected_kp_ids: [...new Set([...validSingle, ...validComprehensive])],
      job_id: "",
      paper_id: ""
    });
  }
  $("#analysis-upload-state").className = "pill success";
  $("#analysis-upload-state").textContent = "上传有效";
  $("#analysis-state").className = "pill success";
  $("#analysis-state").textContent = "分析完成";
  $("#analysis-upload-info").innerHTML = `
    <div class="health-row"><span>上传编号</span><strong>${escapeHtml(data.upload_id || state.flow.upload_id)}</strong></div>
    <div class="health-row"><span>分析编号</span><strong>${escapeHtml(data.analysis_id || state.flow.analysis_id)}</strong></div>
    <div class="health-row"><span>样卷题量</span><strong>${data.question_count ?? "-"} 题</strong></div>
  `;
  const kpDistribution = Array.isArray(data.knowledge_point_distribution)
    ? data.knowledge_point_distribution
    : [];
  const kpByType = data.knowledge_point_distribution_by_type || {};
  const singleKpRows = Array.isArray(kpByType.single_choice) ? kpByType.single_choice : [];
  const comprehensiveKpRows = Array.isArray(kpByType.short_answer) ? kpByType.short_answer : [];
  $("#analysis-result").innerHTML = `
    <div class="stack">
      <div class="empty-state">${escapeHtml(data.style_summary || "暂无风格摘要")}</div>
      ${renderDistributionBlock("题型分布", data.question_type_distribution, {
        single_choice: "单选题",
        multiple_choice: "单选题",
        short_answer: "综合应用题",
        programming: "综合应用题"
      })}
      ${renderDistributionBlock("难度分布", data.difficulty_distribution, {
        easy: "简单",
        medium: "中等",
        hard: "困难"
      })}
      <h3>知识点分布</h3>
      <h4>选择题知识点</h4>
      ${singleKpRows.map(item => `
        <div class="health-row">
          <span>${escapeHtml(item.kp_id)} ${escapeHtml(item.kp_name)}</span>
          <strong>${item.question_count ?? 0} 题 · ${Math.round((item.ratio || 0) * 100)}%</strong>
        </div>
      `).join("") || `<div class="empty-state">暂无选择题知识点分布</div>`}
      <h4>综合题知识点</h4>
      ${comprehensiveKpRows.map(item => `
        <div class="health-row">
          <span>${escapeHtml(item.kp_id)} ${escapeHtml(item.kp_name)}</span>
          <strong>${item.question_count ?? 0} 题 · ${Math.round((item.ratio || 0) * 100)}%</strong>
        </div>
      `).join("") || `<div class="empty-state">暂无综合题知识点分布</div>`}
      <h3>选择题薄弱知识点</h3>
      <div class="stack">
        ${singleCandidates.map(item => `
          <label class="check-row">
            <input type="checkbox" data-single-kp-candidate value="${escapeHtml(item.kp_id)}" ${validSingle.includes(item.kp_id) ? "checked" : ""}>
            <span>${escapeHtml(item.kp_id)} ${escapeHtml(item.kp_name)} · ${item.question_count ?? 0} 题</span>
          </label>
        `).join("") || `<div class="empty-state">暂无可选选择题知识点</div>`}
      </div>
      <h3>综合题薄弱知识点</h3>
      <div class="stack">
        ${comprehensiveCandidates.map(item => `
          <label class="check-row">
            <input type="checkbox" data-comprehensive-kp-candidate value="${escapeHtml(item.kp_id)}" ${validComprehensive.includes(item.kp_id) ? "checked" : ""}>
            <span>${escapeHtml(item.kp_id)} ${escapeHtml(item.kp_name)} · ${item.question_count ?? 0} 题</span>
          </label>
        `).join("") || `<div class="empty-state">暂无可选综合题知识点</div>`}
      </div>
    </div>
  `;
  $("#analysis-to-generate").disabled =
    (validSingle.length === 0 && validComprehensive.length === 0) ||
    !state.flow.analysis_id;
}

function renderAnalysisIdle(message = "") {
  const uploadId = state.flow.upload_id;
  $("#analysis-upload-state").className = uploadId ? "pill warning" : "pill";
  $("#analysis-upload-state").textContent = uploadId ? "等待分析" : "等待上传";
  $("#analysis-state").className = "pill";
  $("#analysis-state").textContent = "尚未分析";
  $("#analysis-upload-info").innerHTML = uploadId
    ? `<div class="health-row"><span>上传编号</span><strong>${escapeHtml(uploadId)}</strong></div>
       <div class="empty-state">${escapeHtml(message || "点击“分析样例卷”生成知识点与难度分布。")}</div>`
    : `<div class="empty-state">请先上传样例卷。</div>`;
  $("#analysis-result").innerHTML = `<div class="empty-state">分析完成后显示题型、难度、知识点分布和薄弱点候选。</div>`;
  $("#run-analysis").disabled = !uploadId;
  $("#analysis-to-generate").disabled = true;
}

async function loadAnalysisPage() {
  if (!state.flow.upload_id) {
    renderAnalysisIdle();
    return;
  }
  if (state.analysis && state.analysis.analysis_id === state.flow.analysis_id) {
    renderAnalysisData(state.analysis);
    return;
  }
  $("#run-analysis").disabled = false;
  try {
    const payload = await api(
      `/api/exams/${encodeURIComponent(state.flow.upload_id)}/analysis`,
      { allowFailure: true }
    );
    if (payload.success && payload.data) {
      saveFlow({ analysis_id: payload.data.analysis_id || state.flow.analysis_id });
      renderAnalysisData(payload.data);
      return;
    }
    renderAnalysisIdle(payload.msg || "尚未生成分析结果");
  } catch (error) {
    renderAnalysisIdle(`尚未恢复分析结果：${error.message}`);
  }
}

$("#run-analysis").addEventListener("click", async () => {
  if (!state.flow.upload_id) {
    toast("请先上传样例卷", true);
    return;
  }
  $("#analysis-state").className = "pill warning";
  $("#analysis-state").textContent = "分析中";
  $("#run-analysis").disabled = true;
  try {
    const payload = await api(
      `/api/exams/${encodeURIComponent(state.flow.upload_id)}/analyze`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ force: true })
      }
    );
    saveFlow({
      analysis_id: payload.data.analysis_id || "",
      selected_kp_ids: [],
      selected_single_kp_ids: [],
      selected_comprehensive_kp_ids: [],
      job_id: "",
      paper_id: ""
    });
    renderAnalysisData(payload.data);
    toast("样卷分析完成");
  } catch (error) {
    $("#analysis-state").className = "pill error";
    $("#analysis-state").textContent = "分析失败";
    $("#analysis-upload-info").innerHTML += `<div class="error-box">${escapeHtml(error.message)}</div>`;
  } finally {
    $("#run-analysis").disabled = !state.flow.upload_id;
  }
});

$("#analysis-result").addEventListener("change", event => {
  if (
    event.target.matches("[data-single-kp-candidate]") ||
    event.target.matches("[data-comprehensive-kp-candidate]")
  ) {
    updateAnalysisSelection();
  }
});

$("#analysis-to-generate").addEventListener("click", () => {
  updateAnalysisSelection();
  if (
    !state.flow.analysis_id ||
    (!state.flow.selected_single_kp_ids.length && !state.flow.selected_comprehensive_kp_ids.length)
  ) {
    toast("请至少选择一个题型组的知识点", true);
    return;
  }
  showPage("generate");
});

function isComprehensiveQuestion(item) {
  return item?.question_type === "short_answer" || item?.question_type === "综合应用题";
}

function currentFlowJobIds() {
  return [...new Set([
    state.flow.single_job_id || "",
    state.flow.comprehensive_job_id || "",
    ...(Array.isArray(state.flow.job_ids) ? state.flow.job_ids : [])
  ])].filter(Boolean);
}

function nextFlowJobIds(questionType, jobId) {
  const singleJobId = questionType === "single_choice"
    ? jobId
    : state.flow.single_job_id || "";
  const comprehensiveJobId = questionType === "short_answer"
    ? jobId
    : state.flow.comprehensive_job_id || "";
  return {
    single_job_id: singleJobId,
    comprehensive_job_id: comprehensiveJobId,
    job_ids: [...new Set([singleJobId, comprehensiveJobId].filter(Boolean))],
    job_id: jobId
  };
}

function questionCardHtml(item) {
  const options = Array.isArray(item.options) ? item.options : [];
  return `
    <article>
      ${flowQuestionMeta(item)}
      <b>${escapeHtml(item.stem_preview || item.stem_text || item.stem || "题干缺失")}</b>
      ${options.length ? `<details><summary>查看选项</summary><ol class="compact-list">${options.map(option => `<li>${escapeHtml(option.label || "")}. ${escapeHtml(option.text || "")}</li>`).join("")}</ol></details>` : ""}
    </article>
  `;
}

async function collectGenerationItems() {
  const jobIds = currentFlowJobIds();
  const payloads = await Promise.all(jobIds.map(jobId =>
    api(`/api/generation/${encodeURIComponent(jobId)}`, { allowFailure: true })
  ));
  const items = [];
  const seen = new Set();
  payloads.forEach((payload, index) => {
    const data = payload.data || {};
    for (const item of visibleQuestions(data.items || [])) {
      const id = String(item.question_id || "");
      if (!id || seen.has(id)) continue;
      seen.add(id);
      items.push({ ...item, _generation_job_id: jobIds[index] });
    }
  });
  return items;
}

function renderGenerationResult(items, jobs, statusMessage, isError = false) {
  const singles = items.filter(item => !isComprehensiveQuestion(item));
  const comprehensives = items.filter(isComprehensiveQuestion);
  const total = items.length;
  $("#generation-state").className = isError ? "pill error" : "pill success";
  $("#generation-state").textContent = isError ? "失败" : `单选 ${singles.length} · 综合 ${comprehensives.length}`;
  $("#generation-result").innerHTML = `
    <div class="result-card">
      <div class="${isError ? "error-box" : "empty-state"}">${escapeHtml(statusMessage)}</div>
      <div class="health-row"><span>生成批次</span><strong>${jobs.map(item => escapeHtml(item)).join(" / ") || "无"}</strong></div>
      <div class="health-row"><span>累计待审核</span><strong>${total} 题</strong></div>
      <h4>选择题结果</h4>
      <div class="result-list">${singles.map(questionCardHtml).join("") || `<div class="empty-state">尚未生成单选题。</div>`}</div>
      <h4>综合题结果</h4>
      <div class="result-list">${comprehensives.map(questionCardHtml).join("") || `<div class="empty-state">尚未生成综合题。</div>`}</div>
    </div>
  `;
}

function renderGenerationContext() {
  const flow = state.flow;
  const singleKps = flow.selected_single_kp_ids || [];
  const comprehensiveKps = flow.selected_comprehensive_kp_ids || [];
  const ready = Boolean(flow.upload_id && flow.analysis_id && (singleKps.length || comprehensiveKps.length));
  $("#generation-context").textContent = ready
    ? `当前分析：${flow.analysis_id} · 选择题知识点：${singleKps.join("、") || "未选"} · 综合题知识点：${comprehensiveKps.join("、") || "未选"}`
    : "请先完成样卷分析，并分别在选择题或综合题组选择知识点。";
  $("#gen-single-knowledge").value = singleKps.join(",");
  $("#gen-single-knowledge").readOnly = true;
  $("#gen-comprehensive-knowledge").value = comprehensiveKps.join(",");
  $("#gen-comprehensive-knowledge").readOnly = true;
  const jobIds = currentFlowJobIds();
  $("#generation-to-review").disabled = jobIds.length === 0;
  if (jobIds.length) {
    $("#generation-state").className = "pill success";
    $("#generation-state").textContent = "已有批次";
    $("#generation-result").innerHTML = `
      <div class="result-card">
        <div class="empty-state">已有生成批次，可直接进入人工审核。</div>
        <div class="health-row"><span>批次 ID</span><strong>${jobIds.map(item => escapeHtml(item)).join(" / ")}</strong></div>
      </div>
    `;
  } else {
    $("#generation-state").className = "pill";
    $("#generation-state").textContent = "未运行";
    $("#generation-result").innerHTML = `<div class="empty-state">生成后显示批次编号、生成数量和候选题。</div>`;
  }
}

async function generateQuestionsByType(questionType) {
  const isSingle = questionType === "single_choice";
  const kps = isSingle
    ? state.flow.selected_single_kp_ids || []
    : state.flow.selected_comprehensive_kp_ids || [];
  const count = Math.max(0, Number(($(isSingle ? "#gen-single-count" : "#gen-comprehensive-count")).value || 0));
  if (!state.flow.upload_id || !state.flow.analysis_id || !kps.length || count < 1 || count > 40) {
    toast("请完成分析，选择当前题型知识点，并设置 1–40 道题量", true);
    showPage("analysis");
    return;
  }
  $("#generation-state").className = "pill warning";
  $("#generation-state").textContent = isSingle ? "单选生成中" : "综合生成中";
  $("#generation-to-review").disabled = true;
  const questionTypeName = isSingle ? "单选题" : "综合应用题";
  const misconceptionTags = isSingle
    ? $("#gen-misconception").value.split(/[,，\s]+/).filter(Boolean)
    : [];
  const body = {
    subject: $("#gen-subject").value || null,
    question_types: [questionTypeName],
    question_type_counts: { [questionTypeName]: count },
    knowledge_points: kps,
    knowledge_points_by_type: { [questionTypeName]: kps },
    misconception_tag_ids: misconceptionTags,
    difficulty: $("#gen-difficulty").value || null,
    year_from: 2009,
    year_to: 2025,
    count,
    include_blind_test: false,
    include_fallback: true,
    seed: 2026,
    upload_id: state.flow.upload_id,
    analysis_id: state.flow.analysis_id
  };
  try {
    const payload = await api("/api/generation/request", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      allowFailure: true
    });
    const data = payload.data || {};
    const statusParts = (payload.success ? [data.note] : [data.note, payload.msg])
      .filter(Boolean)
      .filter((value, index, values) => values.indexOf(value) === index);
    const statusMessage = statusParts.join("；") || (payload.success ? "生成完成" : "生成失败");
    if (payload.success && data.job_id) {
      saveFlow({ ...nextFlowJobIds(questionType, data.job_id), paper_id: "" });
      const allItems = await collectGenerationItems();
      renderGenerationResult(allItems, currentFlowJobIds(), statusMessage);
      $("#generation-to-review").disabled = false;
    } else {
      const allItems = await collectGenerationItems().catch(() => []);
      renderGenerationResult(allItems, currentFlowJobIds(), statusMessage, true);
      $("#generation-to-review").disabled = currentFlowJobIds().length === 0;
    }
  } catch (error) {
    const allItems = await collectGenerationItems().catch(() => []);
    renderGenerationResult(allItems, currentFlowJobIds(), error.message, true);
    $("#generation-to-review").disabled = currentFlowJobIds().length === 0;
  }
}

document.addEventListener("click", event => {
  const button = event.target.closest("[data-generate-type]");
  if (!button) return;
  event.preventDefault();
  generateQuestionsByType(button.dataset.generateType);
});

$("#generate-form").addEventListener("submit", event => {
  event.preventDefault();
  toast("请分别点击“生成单选题”或“生成综合题”", true);
});

$("#generation-to-review").addEventListener("click", () => {
  if (!currentFlowJobIds().length) {
    toast("当前没有可审核的生成批次", true);
    return;
  }
  showPage("review");
});

async function loadPendingReviews() {
  const jobIds = currentFlowJobIds();
  if (!jobIds.length) {
    state.currentBatch = null;
    $("#review-stats").innerHTML = "";
    $("#review-meta").textContent = "当前没有生成批次";
    $("#review-list").innerHTML = `
      <div class="empty-state">
        请先完成 AI 生成题目。
        <div class="question-actions"><button class="btn primary" type="button" data-go="generate">进入生成页</button></div>
      </div>
    `;
    $("#review-to-compose").disabled = true;
    return;
  }
  $("#review-meta").textContent = `正在读取 ${jobIds.length} 个生成批次…`;
  $("#review-to-compose").disabled = true;
  $("#approve-all-review").disabled = true;
  try {
    const payloads = await Promise.all(jobIds.map(jobId =>
      api(`/api/generation/${encodeURIComponent(jobId)}`)
    ));
    const items = [];
    const seen = new Set();
    payloads.forEach((payload, index) => {
      if (!payload.success) throw new Error(payload.msg || `批次 ${jobIds[index]} 读取失败`);
      const data = payload.data || {};
      for (const rawItem of visibleQuestions(data.items || [])) {
        const id = String(rawItem.question_id || "");
        if (!id || seen.has(id)) continue;
        seen.add(id);
        items.push({
          ...rawItem,
          _generation_job_id: jobIds[index],
          review_status: rawItem.review_status === "approved"
            ? "approved"
            : rawItem.review_status === "rejected"
              ? "rejected"
              : "pending_review"
        });
      }
    });
    const approved = items.filter(item => item.review_status === "approved").length;
    const rejected = items.filter(item => item.review_status === "rejected").length;
    const pending = items.length - approved - rejected;
    const singles = items.filter(item => !isComprehensiveQuestion(item));
    const comprehensives = items.filter(isComprehensiveQuestion);
    state.currentBatch = { job_ids: jobIds, items };
    $("#review-stats").innerHTML = [
      ["生成批次", jobIds.length, "单选与综合批次已合并审核"],
      ["单选题", singles.length, "可单独审核"],
      ["综合题", comprehensives.length, "可单独审核"],
      ["已通过", approved, "可进入个性化组卷"],
      ["已拒绝", rejected, "不会进入组卷"],
      ["待审核", pending, pending === 0 ? "审核已完成" : "全部审核后进入组卷"]
    ].map(([label, value, note]) => `
      <article class="stat"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong><small>${escapeHtml(note)}</small></article>
    `).join("");
    $("#review-meta").textContent = `当前审核集共 ${items.length} 题 · 已通过 ${approved} · 已拒绝 ${rejected} · 待审核 ${pending}`;
    $("#review-to-compose").disabled = !(pending === 0 && approved > 0);
    $("#approve-all-review").disabled = pending === 0;
    $("#approve-all-review").textContent = pending === 0 ? "无待审核题" : "一键全部通过";
    $("#review-list").innerHTML = items.map(item => {
      const options = Array.isArray(item.options) ? item.options : [];
      return `
        <article class="question-item">
          ${flowQuestionMeta(item, true)}
          <h3>${escapeHtml(item.stem_text || item.stem_preview || "题干缺失")}</h3>
          <div class="options-grid">
            ${options.map(option => `
              <div class="option-box"><b>${escapeHtml(option.label)}.</b> ${escapeHtml(option.text)}</div>
            `).join("")}
          </div>
          <p><b>答案：</b>${escapeHtml(item.answer || "缺失")}</p>
          <p><b>解析：</b>${escapeHtml(item.explanation_text || "解析缺失")}</p>
          <div class="question-actions">
            <button class="btn small green" type="button" data-decision="approve" data-id="${escapeHtml(item.question_id)}" data-job-id="${escapeHtml(item._generation_job_id || "")}">通过</button>
            <button class="btn small danger" type="button" data-decision="reject" data-id="${escapeHtml(item.question_id)}" data-job-id="${escapeHtml(item._generation_job_id || "")}">拒绝</button>
          </div>
        </article>
      `;
    }).join("") || `<div class="empty-state">当前批次没有可审核题目。</div>`;
  } catch (error) {
    $("#review-meta").textContent = `生成批次读取失败`;
    $("#review-list").innerHTML = `<div class="error-box">${escapeHtml(error.message)}</div>`;
    $("#approve-all-review").disabled = true;
  }
}

async function approveAllPendingReviews() {
  const pendingItems = (state.currentBatch?.items || [])
    .filter(item => item.review_status === "pending_review")
    .filter(item => item._generation_job_id && item.question_id);
  if (!pendingItems.length) {
    toast("当前没有待审核题", true);
    return;
  }
  const button = $("#approve-all-review");
  button.disabled = true;
  let completed = 0;
  try {
    for (const item of pendingItems) {
      button.textContent = `通过中 ${completed + 1}/${pendingItems.length}`;
      await api(`/api/generation/${encodeURIComponent(item._generation_job_id)}/review`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question_id: item.question_id,
          decision: "approve",
          reason_code: null,
          comment: null,
          reviewer: "陈星洁"
        })
      });
      completed += 1;
    }
    saveFlow({ paper_id: "" });
    toast(`已全部通过 ${completed} 题`);
  } catch (error) {
    toast(error.message, true);
  } finally {
    button.textContent = "一键全部通过";
    await loadPendingReviews();
  }
}

document.addEventListener("click", async event => {
  const button = event.target.closest("[data-decision]");
  if (!button) return;
  const decision = button.dataset.decision;
  const jobId = button.dataset.jobId || "";
  if (!jobId) return;
  const reason = decision === "approve" ? "" : prompt("请输入拒绝原因");
  if (decision === "reject" && !reason) return;
  try {
    await api(`/api/generation/${encodeURIComponent(jobId)}/review`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question_id: button.dataset.id,
        decision,
        reason_code: decision === "approve" ? null : "manual_review_reject",
        comment: reason || null,
        reviewer: "陈星洁"
      })
    });
    saveFlow({ paper_id: "" });
    toast("审核结果已保存");
    loadPendingReviews();
  } catch (error) {
    toast(error.message, true);
  }
});

$("#refresh-review").addEventListener("click", loadPendingReviews);
$("#approve-all-review").addEventListener("click", approveAllPendingReviews);
$("#review-to-compose").addEventListener("click", () => {
  if ($("#review-to-compose").disabled) return;
  showPage("compose");
});

function renderFlowPaperResult(data, persisted = false) {
  const resultData = data.result && typeof data.result === "object" ? data.result : data;
  const selectedItems = visibleQuestions(resultData.selected_items || data.selected_items || []);
  const paperId = data.paper_id || state.flow.paper_id;
  if (!paperId) {
    $("#flow-compose-result").innerHTML = `<div class="error-box">组卷成功，但未返回 paper_id。</div>`;
    return;
  }
  saveFlow({ paper_id: paperId });
  $("#flow-compose-state").className = "pill success";
  $("#flow-compose-state").textContent = persisted ? "已恢复" : "组卷完成";
  const constraints = Array.isArray(resultData.constraint_report)
    ? resultData.constraint_report
    : Array.isArray(data.constraint_report)
      ? data.constraint_report
      : [];
  $("#flow-compose-result").innerHTML = `
    <div class="result-card">
      <div class="health-row"><span>试卷 ID</span><strong>${escapeHtml(paperId)}</strong></div>
      <div class="health-row"><span>实际题量 / 得分</span><strong>${resultData.question_count_actual ?? selectedItems.length} / ${resultData.total_score_actual ?? "-"}</strong></div>
      ${constraints.length ? `<div>${constraints.map(item => `
        <div class="constraint-row"><span>${escapeHtml(item.name)}</span><span>${escapeHtml(item.message || "")}</span><span class="pill ${item.passed ? "success" : "warning"}">${item.passed ? "通过" : "未满足"}</span></div>
      `).join("")}</div>` : ""}
      <div class="section-head"><h4>题目顺序</h4><span>默认按样卷结构排序</span></div>
      <div class="question-actions">
        <button class="btn" type="button" data-paper-order="sample_structure" data-order-paper="${escapeHtml(paperId)}">按样卷结构排序</button>
        <button class="btn primary" type="button" data-save-paper-order="${escapeHtml(paperId)}">保存自定义排序</button>
      </div>
      <div class="result-list" id="paper-order-list">
        ${selectedItems.map((item, index) => `
          <article class="order-row" data-question-id="${escapeHtml(item.question_id)}">
            <div>
              <b>${index + 1}. ${escapeHtml(item.stem_preview || item.stem_text || "题干缺失")}</b>
            </div>
            <div class="question-actions">
              <button class="btn small" type="button" data-paper-order-move="up" ${index === 0 ? "disabled" : ""}>上移</button>
              <button class="btn small" type="button" data-paper-order-move="down" ${index === selectedItems.length - 1 ? "disabled" : ""}>下移</button>
            </div>
          </article>
        `).join("") || `<div class="empty-state">当前试卷没有可展示的题目。</div>`}
      </div>
      <div class="question-actions export-actions">
        <button class="btn primary" type="button" data-export-paper="${escapeHtml(paperId)}" data-export-format="docx" data-include-answers="true">下载 Word 含答案</button>
        <button class="btn" type="button" data-export-paper="${escapeHtml(paperId)}" data-export-format="docx" data-include-answers="false">下载 Word 学生卷</button>
        <button class="btn" type="button" data-export-paper="${escapeHtml(paperId)}" data-export-format="json" data-include-answers="true">下载 JSON</button>
      </div>
    </div>
  `;
}

document.addEventListener("click", async event => {
  const moveButton = event.target.closest("[data-paper-order-move]");
  if (moveButton) {
    const row = moveButton.closest(".order-row");
    if (!row) return;
    if (moveButton.dataset.paperOrderMove === "up" && row.previousElementSibling) {
      row.previousElementSibling.before(row);
    } else if (moveButton.dataset.paperOrderMove === "down" && row.nextElementSibling) {
      row.nextElementSibling.after(row);
    }
    document.querySelectorAll("#paper-order-list .order-row").forEach((item, index) => {
      const title = item.querySelector("b");
      if (title) title.textContent = `${index + 1}. ${title.textContent.replace(/^\d+\.\s*/, "")}`;
    });
    return;
  }

  const sampleButton = event.target.closest("[data-paper-order]");
  const saveButton = event.target.closest("[data-save-paper-order]");
  if (!sampleButton && !saveButton) return;
  const paperId = (sampleButton || saveButton)?.dataset.orderPaper || (sampleButton || saveButton)?.dataset.savePaperOrder;
  if (!paperId) return;
  try {
    const body = sampleButton
      ? { order_mode: "sample_structure" }
      : {
          order_mode: "custom",
          question_order: [...document.querySelectorAll("#paper-order-list .order-row")]
            .map(item => item.dataset.questionId)
            .filter(Boolean)
        };
    const payload = await api(`/api/papers/${encodeURIComponent(paperId)}/order`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    });
    if (!payload.success || !payload.data) throw new Error(payload.msg || "排序保存失败");
    renderFlowPaperResult(payload.data);
    toast(payload.msg || "排序已保存");
  } catch (error) {
    toast(error.message, true);
  }
});

async function loadFlowComposePage() {
  const jobIds = currentFlowJobIds();
  if (!jobIds.length) {
    state.currentBatch = null;
    $("#flow-compose-state").className = "pill";
    $("#flow-compose-state").textContent = "等待审核";
    $("#flow-compose-context").innerHTML = `<div class="empty-state">请先完成生成和人工审核。</div>`;
    $("#flow-compose-submit").disabled = true;
    if (!state.flow.paper_id) {
      $("#flow-compose-result").innerHTML = `<div class="empty-state">审核完成后，这里会显示组卷结果和导出按钮。</div>`;
    }
    return;
  }
  try {
    const payloads = await Promise.all(jobIds.map(jobId =>
      api(`/api/generation/${encodeURIComponent(jobId)}`)
    ));
    const items = [];
    const seen = new Set();
    payloads.forEach((payload, index) => {
      if (!payload.success) throw new Error(payload.msg || `批次 ${jobIds[index]} 读取失败`);
      const data = payload.data || {};
      for (const rawItem of visibleQuestions(data.items || [])) {
        const id = String(rawItem.question_id || "");
        if (!id || seen.has(id)) continue;
        seen.add(id);
        items.push({
          ...rawItem,
          _generation_job_id: jobIds[index],
          review_status: rawItem.review_status === "approved"
            ? "approved"
            : rawItem.review_status === "rejected"
              ? "rejected"
              : "pending_review"
        });
      }
    });
    const approved = items.filter(item => item.review_status === "approved");
    const pending = items.filter(item => !["approved", "rejected"].includes(item.review_status)).length;
    const singles = items.filter(item => !isComprehensiveQuestion(item));
    const comprehensives = items.filter(isComprehensiveQuestion);
    state.currentBatch = { job_ids: jobIds, items };
    $("#flow-compose-context").innerHTML = `
      <div class="health-row"><span>审核批次</span><strong>${jobIds.map(item => escapeHtml(item)).join(" / ")}</strong></div>
      <div class="health-row"><span>已通过单选 / 综合</span><strong>${singles.filter(item => item.review_status === "approved").length} / ${comprehensives.filter(item => item.review_status === "approved").length}</strong></div>
      <div class="health-row"><span>已通过题量</span><strong>${approved.length} 题</strong></div>
      <div class="health-row"><span>待审核题量</span><strong>${pending} 题</strong></div>
      <div class="health-row"><span>组卷规则</span><strong>仅使用 approved 题，rejected 题不会进入试卷</strong></div>
    `;
    const canCompose = pending === 0 && approved.length > 0;
    $("#flow-compose-submit").disabled = !canCompose;
    $("#flow-compose-state").className = `pill ${canCompose ? "success" : "warning"}`;
    $("#flow-compose-state").textContent = canCompose ? "可组卷" : "等待审核完成";
    if (canCompose) {
      $("#flow-paper-count").max = String(approved.length);
      $("#flow-paper-count").value = String(approved.length);
      updateFlowPaperScore();
    }
    if (state.flow.paper_id) {
      try {
        const paperPayload = await api(`/api/papers/${encodeURIComponent(state.flow.paper_id)}`, {
          allowFailure: true
        });
        if (paperPayload.success && paperPayload.data) {
          renderFlowPaperResult(paperPayload.data, true);
          return;
        }
      } catch {
        // README 的 ID 链在刷新后仍可保留 paper_id，详情恢复失败时继续提供导出入口。
      }
      renderFlowPaperResult({
        paper_id: state.flow.paper_id,
        selected_items: []
      }, true);
    }
  } catch (error) {
    $("#flow-compose-context").innerHTML = `<div class="error-box">${escapeHtml(error.message)}</div>`;
    $("#flow-compose-submit").disabled = true;
  }
}

function updateFlowPaperScore() {
  const approvedItems = (state.currentBatch?.items || []).filter(item => item.review_status === "approved");
  const totalApproved = approvedItems.length;
  if (!totalApproved) return;
  const count = Math.min(totalApproved, Math.max(1, Number($("#flow-paper-count").value || 1)));
  const singleCountApproved = approvedItems.filter(item => !isComprehensiveQuestion(item)).length;
  const comprehensiveCountApproved = totalApproved - singleCountApproved;
  const singleRatio = singleCountApproved / totalApproved;
  const singleCount = Math.min(count, Math.round(count * singleRatio));
  const comprehensiveCount = count - singleCount;
  const singleScore = Math.max(0, Number($("#flow-paper-single-score").value || 2));
  const comprehensiveScore = Math.max(0, Number($("#flow-paper-comprehensive-score").value || 10));
  $("#flow-paper-score").value = String(
    singleCount * singleScore + comprehensiveCount * comprehensiveScore
  );
}

["#flow-paper-count", "#flow-paper-single-score", "#flow-paper-comprehensive-score"]
  .forEach(selector => $(selector).addEventListener("input", updateFlowPaperScore));

$("#flow-compose-form").addEventListener("submit", async event => {
  event.preventDefault();
  const jobIds = currentFlowJobIds();
  if (!jobIds.length) {
    toast("请先完成生成和人工审核", true);
    return;
  }
  $("#flow-compose-submit").disabled = true;
  $("#flow-compose-state").className = "pill warning";
  $("#flow-compose-state").textContent = "组卷中";
  const items = state.currentBatch?.items || [];
  const approvedItems = items.filter(item => item.review_status === "approved");
  const kpIds = state.flow.selected_kp_ids.length
    ? state.flow.selected_kp_ids
    : [...new Set(approvedItems.map(item => item.primary_kp_id).filter(Boolean))];
  const weights = Object.fromEntries(kpIds.map(kpId => [kpId, 1.0]));
  try {
    const payload = await api("/api/papers/personalized-preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        student_id: "demo-student",
        paper_title: $("#flow-paper-title").value.trim() || "408 薄弱知识点个性化练习",
        question_count: Math.max(1, Number($("#flow-paper-count").value)),
        total_score: Math.max(1, Number($("#flow-paper-score").value)),
        time_limit: Math.max(5, Number($("#flow-paper-time").value)),
        weak_knowledge_weights: weights,
        subject: null,
        only_approved: true,
        generation_job_id: jobIds[0],
        generation_job_ids: jobIds,
        score_per_type: {
          "单选题": Math.max(0, Number($("#flow-paper-single-score").value || 2)),
          "综合应用题": Math.max(0, Number($("#flow-paper-comprehensive-score").value || 10))
        },
        include_blind_test: false,
        include_fallback: false,
        seed: 2026
      }),
      allowFailure: true
    });
    if (!payload.data) throw new Error(payload.msg || "组卷失败");
    const selected = visibleQuestions(payload.data.selected_items || []);
    if (!payload.success || !selected.length) {
      throw new Error(payload.msg || "当前 approved 题不足以组卷");
    }
    renderFlowPaperResult(payload.data);
    toast("已使用全部 approved 单选题和综合题完成组卷");
  } catch (error) {
    $("#flow-compose-state").className = "pill error";
    $("#flow-compose-state").textContent = "组卷失败";
    $("#flow-compose-result").innerHTML = `<div class="error-box">${escapeHtml(error.message)}</div>`;
  } finally {
    $("#flow-compose-submit").disabled = !(state.currentBatch?.items || []).some(item => item.review_status === "approved");
  }
});

$("#compose-blueprint")?.addEventListener("change", event => {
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

$("#compose-form")?.addEventListener("submit", async event => {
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

$("#personalized-generate")?.addEventListener("click", async () => {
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

$("#generated-bank-filters")?.addEventListener("submit", event => {
  event.preventDefault();
  loadGeneratedBank(1).catch(error => toast(error.message, true));
});
$("#generated-prev")?.addEventListener("click", () => loadGeneratedBank(state.generatedPage - 1).catch(error => toast(error.message, true)));
$("#generated-next")?.addEventListener("click", () => loadGeneratedBank(state.generatedPage + 1).catch(error => toast(error.message, true)));
$("#refresh-generated-bank")?.addEventListener("click", loadGeneratedBankPage);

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

$("#blind-form")?.addEventListener("submit", async event => {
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

$("#refresh-blind")?.addEventListener("click", loadBlindPage);

$("#prewarm-cache")?.addEventListener("click", async event => {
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

$("#export-stage4-metrics")?.addEventListener("click", async () => {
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

$("#refresh-metrics")?.addEventListener("click", loadMetrics);
$("#reset-flow").addEventListener("click", () => {
  if (!confirm("确定重置当前上传、分析、生成和组卷状态吗？")) return;
  resetFlowState();
  toast("流程状态已重置");
});

renderFlowStatus();
Promise.all([loadHealth(), loadFacets()])
  .then(() => {
    const requestedPage = location.hash.slice(1);
    const initialPage = requestedPage && $(`#${requestedPage}.page`) ? requestedPage : "upload";
    showPage(initialPage, false);
  })
  .catch(error => toast(error.message, true));
