// 백엔드 API 호출 (연결표: backend/docs/frontend_api.md)
const BASE = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");

export const apiUrl = (path) => `${BASE}${path}`;

// status 0 = 서버에 연결하지 못함 (이때만 데모 데이터로 대신 보여 준다)
export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

async function request(path, { method = "GET", json, form } = {}) {
  let res;
  try {
    res = await fetch(apiUrl(path), {
      method,
      headers: json ? { "Content-Type": "application/json" } : undefined,
      body: form ?? (json ? JSON.stringify(json) : undefined),
    });
  } catch {
    throw new ApiError("서버에 연결할 수 없습니다", 0);
  }
  if (!res.ok) {
    let msg = `요청 실패 (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") msg = body.detail;
    } catch { /* 본문 없음 */ }
    throw new ApiError(msg, res.status);
  }
  return res.status === 204 ? null : res.json();
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// fn 결과가 done을 만족할 때까지 interval마다 다시 부른다. retryOn에 있는 상태 코드는 재시도한다.
export async function poll(fn, done, { interval = 2000, timeout = 15 * 60 * 1000, onTick, retryOn = [] } = {}) {
  const until = Date.now() + timeout;
  for (;;) {
    try {
      const value = await fn();
      onTick?.(value);
      if (done(value)) return value;
    } catch (e) {
      if (!(e instanceof ApiError) || !retryOn.includes(e.status)) throw e;
    }
    if (Date.now() > until) throw new ApiError("응답 대기 시간이 지났습니다", -1);
    await sleep(interval);
  }
}

export const api = {
  uploadVideo(file, cameraName) {
    const form = new FormData();
    form.append("file", file);
    if (cameraName) form.append("camera_name", cameraName);
    return request("/videos", { method: "POST", form });
  },
  createJob: (videoId) => request("/analysis-jobs", { method: "POST", json: { video_id: videoId } }),
  getJob: (jobId) => request(`/analysis-jobs/${jobId}`),
  listJobs: () => request("/analysis-jobs?limit=20"),
  listEvents: (jobId) => request(`/analysis-jobs/${jobId}/events`),
  getEvent: (eventId) => request(`/events/${eventId}`),
  decide: (eventId, decision) => request(`/events/${eventId}/decisions`, { method: "POST", json: { decision } }),
  getReport: (eventId) => request(`/events/${eventId}/report`),
};

const FINISHED = ["SUCCEEDED", "FAILED"];

// 업로드 → 분석 → 사건 상세까지. onStage(UPLOAD | QUEUED | PREPROCESSING | ANALYZING | VERIFYING)
export async function analyzeVideo(file, onStage) {
  onStage("UPLOAD");
  const video = await api.uploadVideo(file);
  const created = await api.createJob(video.id);
  return loadAnalysis(created.id, onStage);
}

export async function loadAnalysis(jobId, onStage = () => {}) {
  const job = await poll(() => api.getJob(jobId), (j) => FINISHED.includes(j.status), {
    onTick: (j) => onStage(j.status === "QUEUED" ? "QUEUED" : j.stage || "QUEUED"),
  });
  if (job.status === "FAILED") throw new ApiError(job.error_message || "분석에 실패했습니다", 500);
  const events = await api.listEvents(job.id);
  const details = await Promise.all(events.map((e) => api.getEvent(e.id)));
  return { details, isMock: job.is_mock };
}

// 승인 후 리포트가 끝날 때까지 기다린다 (생성 직후 404는 재시도)
export const waitReport = (eventId) =>
  poll(() => api.getReport(eventId), (r) => FINISHED.includes(r.status), { retryOn: [404], timeout: 5 * 60 * 1000 });
