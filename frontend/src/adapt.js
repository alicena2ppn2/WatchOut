// 백엔드 응답 → 화면 데이터(cases.js 형식). 필드 대응은 backend/docs/frontend_api.md
import { apiUrl } from "./api.js";

export const EVENT_LABEL = {
  unpaid_exit: "미결제 반출",
  vandalism: "기물 파손",
  smoking: "흡연",
  abandonment: "유기",
  long_stay: "장시간 체류",
  normal: "이상 없음",
  unclear: "판단 보류",
};

const STATUS = { PENDING_REVIEW: "pending", APPROVED: "approved", REJECTED: "rejected" };
const VERDICT = { SUPPORTED: "sup", CONTRADICTED: "ref", INSUFFICIENT: "und" };

const pad = (n) => String(n).padStart(2, "0");

// 영상 기준 초 → "00:01:14"
const clock = (sec) => {
  const s = Math.max(0, Math.round(sec));
  return `${pad(Math.floor(s / 3600))}:${pad(Math.floor((s % 3600) / 60))}:${pad(s % 60)}`;
};

const KST = new Intl.DateTimeFormat("ko-KR", {
  timeZone: "Asia/Seoul", month: "2-digit", day: "2-digit",
  hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23",
});
const kstParts = (date) => Object.fromEntries(KST.formatToParts(date).map((p) => [p.type, p.value]));

export function eventToCase(d) {
  const frames = d.evidence_frames ?? [];
  const claims = d.claims ?? [];
  const ts = frames.map((f) => f.timestamp_sec);

  // 재생바 범위: 후보 구간·사건 구간·근거 프레임을 모두 포함
  const lo = Math.min(d.start_sec, d.candidate_start_sec ?? d.start_sec, ...ts);
  const hi = Math.max(d.end_sec, d.candidate_end_sec ?? d.end_sec, ...ts);
  const offset = Math.max(0, Math.floor(lo));
  const dur = Math.max(1, Math.ceil(hi) - offset);

  // 촬영 시작 시각을 알면 KST 시각, 모르면 영상 기준 시간
  const base = d.start_at ? Date.parse(d.start_at) - d.start_sec * 1000 : null;
  const at = (sec) => (base === null ? null : kstParts(new Date(base + sec * 1000)));
  const label = (sec) => {
    const p = at(sec);
    return p ? `${p.hour}:${p.minute}:${p.second}` : clock(sec);
  };
  const start = at(d.start_sec);

  const typeLabel = EVENT_LABEL[d.event_type] ?? d.event_type;
  const cam = d.camera_name || "카메라 정보 없음";

  return {
    source: "api",
    id: d.id,
    status: STATUS[d.review_status] ?? "pending",
    prio: 3, // priority 산정 기준 합의 전 (백엔드 값이 모두 0) — 서버 정렬 순서를 유지
    title: ["normal", "unclear"].includes(d.event_type) ? typeLabel : `${typeLabel} 의심`,
    desc: d.summary,
    cam,
    camShort: cam,
    camId: d.camera_name || "CAM",
    timeLabel: start ? `${start.month}.${start.day} ${start.hour}:${start.minute}` : `영상 ${clock(d.start_sec)}`,
    clockNote: base === null ? "영상 기준" : "KST",
    range: [label(offset), label(offset + dur)],
    offset,
    dur,
    sus: [d.start_sec - offset, Math.max(d.end_sec, d.start_sec) - offset],
    img: frames[0] ? apiUrl(frames[0].image_url) : null,
    flag: "의심 구간 감지됨",
    videoUrl: apiUrl(`/videos/${d.video_id}/file`),
    frames: frames.map((f) => ({
      id: f.frame_id,
      st: "근거 프레임",
      ts: label(f.timestamp_sec),
      img: apiUrl(f.image_url),
      t: claims.find((c) => c.frame_ids?.includes(f.frame_id))?.text ?? f.frame_id,
      d: f.description ?? "",
      at: f.timestamp_sec - offset,
    })),
    obs: claims.map((c) => c.text),
    unk: d.uncertain_points ?? [],
    claims: claims.map((c) => ({
      c: c.text,
      v: VERDICT[c.verdict] ?? "pend",
      e: c.verdict_reason ?? (c.verdict ? "" : "근거 검증 전"),
    })),
    verification: { status: d.verification_status, reason: d.verification_reason },
    isMock: d.is_mock,
  };
}

export function reportToPanel(r) {
  const cited = (r.sources ?? []).filter((s) => s.cited).sort((a, b) => a.rank - b.rank);
  const num = new Map(cited.map((s, i) => [s.id, `S${i + 1}`]));
  return {
    state: r.status === "SUCCEEDED" ? "ready" : "failed",
    error: r.error_message,
    isMock: r.is_mock,
    notFound: r.guidance_status === "NOT_FOUND",
    guidance: (r.content?.guidance ?? []).map((g) => ({
      text: g.text,
      refs: (g.citation_ids ?? []).map((id) => num.get(id)).filter(Boolean),
    })),
    warnings: r.content?.warnings ?? [],
    sources: cited.map((s) => ({
      n: num.get(s.id),
      t: s.locator ? `${s.document_title} · ${s.locator}` : s.document_title,
      k: "대응 문서",
    })),
  };
}
