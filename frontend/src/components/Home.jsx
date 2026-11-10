import { useEffect, useRef, useState } from "react";
import { ShieldIcon, UploadFileIcon } from "./icons.jsx";
import { analyzeVideo, api, loadAnalysis } from "../api.js";
import { eventToCase } from "../adapt.js";

const ANALYZE_STEPS = ["프레임 추출", "객체 추적", "행동 인식(VLM)", "교차 검증", "증거 프레임 선별"];
const SAMPLE_FILE = "편의점_스낵코너_CAM02.mp4";

const FEATURES = [
  {
    tone: "blue",
    icon: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="3"/></svg>,
    title: "의심 행동만 골라내기",
    desc: "장시간 배회, 상품 은닉, 미결제 이탈을 AI가 찾아 우선순위대로 보여줍니다.",
  },
  {
    tone: "purple",
    icon: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="4" y="4" width="16" height="16" rx="3"/><path d="m8 15 3-3 2 2 3-4"/></svg>,
    title: "핵심 장면 3컷 요약",
    desc: "체류 → 은닉 → 이탈, 결정적인 세 장면과 시각만 확인하면 됩니다.",
  },
  {
    tone: "green",
    icon: <ShieldIcon><path d="m9 12 2 2 4-4"/></ShieldIcon>,
    title: "112 신고서 자동 작성",
    desc: "승인 한 번이면 인상착의·피해 품목이 담긴 경위 요약이 만들어집니다.",
  },
];

const STEPS = [
  ["영상 업로드", "CCTV에서 백업한 영상 파일을 끌어다 놓습니다."],
  ["AI 분석", "평균 18초 안에 의심 구간을 찾아냅니다."],
  ["결과 검토", "근거 장면을 보고 승인 또는 오탐 처리합니다."],
  ["신고·조치", "자동 작성된 경위 요약으로 바로 신고합니다."],
];

const FAQ = [
  ["기존 매장 CCTV 카메라와 호환되나요?", "별도 장비 교체 없이, 기존 DVR/NVR에서 백업한 MP4·AVI·MKV 영상 파일이면 그대로 분석할 수 있습니다."],
  ["오탐지가 발생하면 어떻게 하나요?", "모든 사건은 점주님의 승인 전까지 '확인 필요' 상태로 남습니다. 정상 거래라면 [오탐 처리]를 누르면 리포트가 생성되지 않습니다."],
  ["경찰 신고 시 법적 증거 효력이 있나요?", "AI 요약은 신고를 돕는 참고 자료이며, 증거 효력은 원본 영상에 있습니다. 원본 영상을 반드시 함께 보존·제출해 주세요."],
  ["첫 이용 시 비용이 청구되나요?", "신규 매장은 첫 분석 3회를 무료로 이용할 수 있으며, 카드 등록 없이 바로 시작할 수 있습니다."],
];

// 백엔드 분석 단계 → 진행률·표시 문구
const STAGES = {
  UPLOAD: [8, "영상 업로드"],
  QUEUED: [18, "분석 대기"],
  PREPROCESSING: [35, "구간 선정·프레임 추출"],
  ANALYZING: [60, "행동 인식(VLM)"],
  VERIFYING: [85, "근거 검증"],
};

function UploadPanel({ onAnalyzed, onError }) {
  const [file, setFile] = useState(null);
  const [progress, setProgress] = useState(0);
  const [stepLabel, setStepLabel] = useState("");
  const [over, setOver] = useState(false);
  const busy = file !== null;
  const timer = useRef(null);
  const input = useRef(null);
  const alive = useRef(true);

  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; clearInterval(timer.current); };
  }, []);

  const reset = () => { setFile(null); setProgress(0); setStepLabel(""); };

  // 데모: 진행 애니메이션 후 cases.js 데이터로 이동
  const runDemo = (name, message) => {
    setFile(name);
    let p = 0;
    timer.current = setInterval(() => {
      p = Math.min(100, p + 4 + Math.random() * 6);
      setProgress(p);
      setStepLabel(ANALYZE_STEPS[Math.min(ANALYZE_STEPS.length - 1, Math.floor(p / 20))]);
      if (p >= 100) {
        clearInterval(timer.current);
        setTimeout(() => {
          if (!alive.current) return;
          reset();
          onAnalyzed(null, message);
        }, 400);
      }
    }, 120);
  };

  // 실제 파일: 백엔드 업로드·분석. 실패하면 오류를 표시한다.
  const runReal = async (f) => {
    setFile(f.name);
    try {
      const { details, isMock } = await analyzeVideo(f, (stage) => {
        const [p, l] = STAGES[stage] ?? STAGES.QUEUED;
        setProgress(p);
        setStepLabel(l);
      });
      if (!alive.current) return;
      setProgress(100);
      reset();
      const cases = details.map(eventToCase);
      onAnalyzed({ cases, isMock }, isMock && cases.length
        ? `분석 완료(데모 모듈) — 의심 사건 ${cases.length}건이 감지되었습니다`
        : undefined);
    } catch (e) {
      if (!alive.current) return;
      reset();
      onError(`분석하지 못했습니다 — ${e.message}`);
    }
  };

  const analyzeFile = (f) => { if (!busy) runReal(f); };
  const analyzeSample = () => { if (!busy) runDemo(SAMPLE_FILE); };

  const onDrop = (e) => {
    e.preventDefault();
    setOver(false);
    const f = e.dataTransfer.files[0];
    if (f) analyzeFile(f);
  };

  return (
    <div className="upload-card">
      <label
        className={`drop${over ? " over" : ""}${busy ? " busy" : ""}`}
        onClick={(e) => { if (busy) e.preventDefault(); }}
        onDragEnter={(e) => { e.preventDefault(); setOver(true); }}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={(e) => { e.preventDefault(); setOver(false); }}
        onDrop={onDrop}
      >
        <input
          ref={input}
          type="file"
          accept="video/*,.mp4,.avi,.mkv"
          hidden
          onChange={(e) => { const f = e.target.files[0]; if (f) analyzeFile(f); e.target.value = ""; }}
        />
        <span className="drop-ic"><UploadFileIcon /></span>
        {busy ? (
          <>
            <b>‘{file}’ 분석 중…</b>
            <div className="prog-wrap">
              <div className="bar"><i style={{ width: `${progress}%` }}></i></div>
              <span>{Math.round(progress)}% · {stepLabel}</span>
            </div>
          </>
        ) : (
          <>
            <b>분석할 영상을 이곳에 끌어다 놓거나 클릭해 선택하세요</b>
            <span>MP4, AVI, MKV 지원 · 최대 2GB</span>
          </>
        )}
      </label>
      <div className="upload-acts">
        <button className="btn btn-primary btn-lg" type="button" disabled={busy} onClick={() => input.current?.click()}>
          영상 선택하고 분석 시작
        </button>
        <button className="btn btn-soft btn-lg" type="button" disabled={busy} onClick={analyzeSample}>
          <svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>
          샘플 영상으로 체험
        </button>
      </div>
      <p className="upload-note">
        <ShieldIcon><path d="m8.5 12 2.5 2.5 4.5-5"/></ShieldIcon>
        암호화 전송 · 분석 후 원본 30일 내 파기
      </p>
    </div>
  );
}

export default function Home({ onAnalyzed, onError }) {
  const [jobs, setJobs] = useState([]);
  const [loadingJob, setLoadingJob] = useState(null);
  useEffect(() => {
    let active = true;
    api.listJobs().then((rows) => { if (active) setJobs(rows); }).catch(() => {});
    return () => { active = false; };
  }, []);
  const openJob = async (jobId) => {
    setLoadingJob(jobId);
    try {
      const { details, isMock } = await loadAnalysis(jobId);
      onAnalyzed({ cases: details.map(eventToCase), isMock });
    } catch (e) {
      onError(e.message);
    } finally {
      setLoadingJob(null);
    }
  };
  return (
    <div id="viewHome">
      <section className="hero" id="upload">
        <div className="hero-txt">
          <h1>무인매장 CCTV,<br />이제 <em>AI가 대신</em> 봅니다.</h1>
          <p className="lead">의심 장면만 골라 보여주고, 신고서까지 자동으로 만들어 드려요.</p>
        </div>
        <UploadPanel onAnalyzed={onAnalyzed} onError={onError} />
      </section>

      {jobs.length > 0 && <section className="home-sec">
        <h2 className="section-title">최근 분석 결과</h2>
        <p>웹 분석과 가져온 배치 결과를 다시 열 수 있습니다.</p>
        {jobs.map((job) => <p key={job.id}>
          <button className="btn btn-soft" type="button" disabled={loadingJob !== null || job.status === "FAILED"}
            onClick={() => openJob(job.id)}>
            {job.config?.experiment_id || job.id.slice(0, 8)} · {job.status} · {job.is_mock ? "데모" : "실제 분석"}
            {loadingJob === job.id ? " · 결과 대기 중…" : ""}
          </button>
          {job.error_message && <span> {job.error_message}</span>}
        </p>)}
      </section>}

      <section className="home-sec">
        <h2 className="section-title">주요 기능</h2>
        <div className="feats">
          {FEATURES.map((f) => (
            <article key={f.title} className="feat">
              <span className={`fi fi-${f.tone}`}>{f.icon}</span>
              <h3>{f.title}</h3>
              <p>{f.desc}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="home-sec" id="guide">
        <h2 className="section-title">이용 절차</h2>
        <ol className="howto">
          {STEPS.map(([t, d], i) => (
            <li key={t}>
              <span className="step-num">{String(i + 1).padStart(2, "0")}</span>
              <h3>{t}</h3>
              <p>{d}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="home-sec">
        <h2 className="section-title">자주 묻는 질문</h2>
        <div className="faq">
          {FAQ.map(([q, a]) => (
            <details key={q}><summary><span><b className="faq-q">Q.</b>{q}</span></summary><p>{a}</p></details>
          ))}
        </div>
      </section>
    </div>
  );
}
