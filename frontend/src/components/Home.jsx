import { useEffect, useRef, useState } from "react";
import { HUD_IMG } from "../data/cases.js";
import { GridIcon, ShieldIcon, UploadFileIcon } from "./icons.jsx";

const ANALYZE_STEPS = ["프레임 추출", "객체 추적", "행동 인식(VLM)", "교차 검증", "증거 프레임 선별"];
const SAMPLE_FILE = "편의점_스낵코너_CAM02.mp4";

const FAQ = [
  ["기존 매장 CCTV 카메라와 호환되나요?", "별도 장비 교체 없이, 기존 DVR/NVR에서 백업한 MP4·AVI·MKV 영상 파일이면 그대로 분석할 수 있습니다."],
  ["오탐지가 발생하면 어떻게 하나요?", "모든 사건은 점주님의 승인 전까지 '확인 필요' 상태로 남습니다. 정상 거래라면 [미승인]을 눌러 오탐으로 처리하면 리포트가 생성되지 않습니다."],
  ["경찰 신고 시 법적 증거 효력이 있나요?", "AI 요약은 신고를 돕는 참고 자료이며, 증거 효력은 원본 영상에 있습니다. 원본 영상을 반드시 함께 보존·제출해 주세요."],
  ["첫 이용 시 비용이 청구되나요?", "신규 매장은 첫 분석 3회를 무료로 이용할 수 있으며, 카드 등록 없이 바로 시작할 수 있습니다."],
];

function UploadPanel({ onAnalyzed }) {
  const [file, setFile] = useState(null);
  const [progress, setProgress] = useState(0);
  const [over, setOver] = useState(false);
  const busy = file !== null;
  const timer = useRef(null);

  useEffect(() => () => clearInterval(timer.current), []);

  const analyze = (name) => {
    if (busy) return;
    setFile(name);
    let p = 0;
    timer.current = setInterval(() => {
      p = Math.min(100, p + 4 + Math.random() * 6);
      setProgress(p);
      if (p >= 100) {
        clearInterval(timer.current);
        setTimeout(() => {
          setFile(null);
          setProgress(0);
          onAnalyzed();
        }, 400);
      }
    }, 120);
  };

  const onDrop = (e) => {
    e.preventDefault();
    setOver(false);
    const f = e.dataTransfer.files[0];
    if (f) analyze(f.name);
  };

  return (
    <div className="panel up">
      <div className="ph">
        <UploadFileIcon />
        간편 CCTV 영상 분석 접수
        <span className="sub"><i className="gdot"></i>GPU 가속 대기열 여유 (즉시 처리 가능)</span>
      </div>
      <label
        className={`drop${over ? " over" : ""}`}
        onClick={(e) => { if (busy || e.target.closest("[data-sample]")) e.preventDefault(); }}
        onDragEnter={(e) => { e.preventDefault(); setOver(true); }}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={(e) => { e.preventDefault(); setOver(false); }}
        onDrop={onDrop}
      >
        <input
          type="file"
          accept="video/*,.mp4,.avi,.mkv"
          hidden
          onChange={(e) => { const f = e.target.files[0]; if (f) analyze(f.name); e.target.value = ""; }}
        />
        <span className="drop-ic"><UploadFileIcon /></span>
        {busy ? (
          <>
            <b>‘{file}’ 분석 중…</b>
            <span>데모 환경입니다. 분석이 끝나면 샘플 사건 결과로 이동합니다.</span>
            <div className="prog-wrap">
              <div className="bar"><i style={{ width: `${progress}%` }}></i></div>
              <span className="mono">
                {Math.round(progress)}% · {ANALYZE_STEPS[Math.min(ANALYZE_STEPS.length - 1, Math.floor(progress / 20))]}
              </span>
            </div>
          </>
        ) : (
          <>
            <b>CCTV 녹화 영상을 여기에 끌어다 놓거나 클릭하여 선택하세요</b>
            <span>MP4, AVI, MKV 포맷을 완벽 지원하며, 단일 파일 기준 최대 2GB까지 초고속 비전 인퍼런스를 제공합니다.</span>
          </>
        )}
        <span className="drop-opts">
          <span className="opt"><GridIcon />다중 카메라 일괄 분석 (CAM 1~4)</span>
          <button
            type="button"
            className="opt opt-mint"
            data-sample
            onClick={(e) => { e.preventDefault(); e.stopPropagation(); analyze(SAMPLE_FILE); }}
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="12" cy="12" r="9"/><path d="m10 8.5 5 3.5-5 3.5z" fill="currentColor"/></svg>
            분석 샘플 영상 즉시 테스트 (편의점 스낵 코너)
          </button>
        </span>
      </label>
      <div className="up-foot">
        <span><ShieldIcon><path d="m8.5 12 2.5 2.5 4.5-5"/></ShieldIcon>개인정보보호법 준수 및 안심 암호화 전송 (SHA-256 적용, 분석 후 원본 30일 내 안전 파기)</span>
        <span>평균 분석 소요시간: 10분 녹화본 기준 약 18초</span>
      </div>
    </div>
  );
}

export default function Home({ onGo, onAnalyzed }) {
  return (
    <div id="viewHome">
      <section className="hero">
        <h1>무인매장 CCTV, 이제 직접 다 보지 마세요.<br /><em>AI가 의심 행동만 3초 만에</em> 짚어냅니다.</h1>
        <p className="lead">매장 내 장시간 체류, 상품 은닉, 키오스크 미결제 이탈까지 비전 AI가 정밀 분석하고<br className="br" />경찰 신고용 경위서까지 1분 만에 자동 완성합니다.</p>
        <div className="cta">
          <button className="btn btn-primary btn-lg" type="button" onClick={() => onGo("upload")}>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2"><path d="M7 18a5 5 0 0 1-.5-9.97A6 6 0 0 1 18 9a4.5 4.5 0 0 1-.5 9"/><path d="M12 12v8m0-8-3 3m3-3 3 3"/></svg>
            영상 업로드하고 분석 시작하기
          </button>
          <button className="btn btn-ghost btn-lg" type="button" onClick={() => onGo("console")}>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="m10 9 5 3-5 3z" fill="currentColor"/></svg>
            샘플 데모 체험하기
          </button>
        </div>
        <div className="stats">
          <div><b>96.4<small>%</small></b><span>이상행동 탐지 정확도</span></div>
          <div><b>1<small>분 미만</small></b><span>112 경위서 자동 완성</span></div>
          <div><b>99.1<small>%</small></b><span>오탐 방지 교차검증</span></div>
          <div><b>24<small>H</small></b><span>실시간 신고 서식 연동</span></div>
        </div>
      </section>

      <section className="home-sec" id="upload">
        <UploadPanel onAnalyzed={onAnalyzed} />
      </section>

      <section className="home-sec">
        <div className="sec-head center">
          <span className="eyebrow">CORE SURVEILLANCE VALUES</span>
          <h2>점주님의 시간과 재산을 지키는 3대 안심 기능</h2>
          <p>반복되는 긴 영상 재생에 지치셨나요? WatchOut! AI가 의심되는 장면만 핀셋처럼 추출합니다.</p>
        </div>
        <div className="feats">
          <article className="feat">
            <span className="fi fi-red"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="3"/></svg></span>
            <div className="ftag"><span className="code c-red">REALTIME ANOMALY</span>신뢰도 98.2%</div>
            <h3>AI 이상행동 즉시 탐지</h3>
            <p>매장 사각지대에서의 장시간 배회, 진열장 상품을 외투나 가방에 은닉하는 동작, 키오스크 결제 시도 없이 게이트를 이탈하는 패턴을 초정밀 감지합니다.</p>
            <div className="fspec"><span>감지 알고리즘</span><b>VLM + 스켈레톤 트래킹</b></div>
          </article>
          <article className="feat">
            <span className="fi fi-mint"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="4" y="4" width="16" height="16" rx="2"/><path d="m8 15 3-3 2 2 3-4"/></svg></span>
            <div className="ftag"><span className="code c-mint">3-SHOT PROOF</span>영상 요약 자동화</div>
            <h3>3단계 핵심 증거 프레임 요약</h3>
            <p>몇 시간 분량의 영상을 끝까지 지켜볼 필요가 없습니다. [의심 체류] → [물품 은닉 순간] → [결제 미이행 이탈]의 결정적인 3개의 스냅샷과 시간대를 압축 제공합니다.</p>
            <div className="fspec"><span>증거 타임스탬프</span><b>T1 / T2 / T3 자동 마킹</b></div>
          </article>
          <article className="feat">
            <span className="fi fi-blue"><ShieldIcon><path d="m9 12 2 2 4-4"/></ShieldIcon></span>
            <div className="ftag"><span className="code c-blue">POLICE FORMAT</span>원클릭 출력</div>
            <h3>경찰 신고용 112 경위서 자동 생성</h3>
            <p>사건 발생 일시, 용의자 인상착의(옷 색상, 마스크 여부 등), 피해 추정 품목이 포함된 경찰청 표준 양식 경위서를 생성하여 텍스트로 복사하거나 PDF로 즉시 인쇄할 수 있습니다.</p>
            <div className="fspec"><span>서식 연동</span><b>112 표준 진술서 서식 지원</b></div>
          </article>
        </div>
      </section>

      <section className="home-sec" id="guide">
        <div className="sec-head split">
          <div><span className="eyebrow">HOW IT WORKS</span><h2>간단한 4단계 안심 이용 절차</h2></div>
          <p>복잡한 매뉴얼 없이 파일 선택 하나로 모든 분석 과정이 자동으로 진행됩니다.</p>
        </div>
        <div className="howto">
          <div className="hstep">
            <div className="hs-top"><span className="code c-mint">STEP 01</span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M14 3H6v18h12V7z"/><path d="M14 3v4h4"/></svg></div>
            <h4>영상 업로드</h4><p>매장 CCTV에서 백업한 영상 파일(MP4, AVI 등)을 드래그하여 등록합니다.</p><b>드래그 앤 드롭 지원</b>
          </div>
          <div className="hstep">
            <div className="hs-top"><span className="code c-mint">STEP 02</span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="4" y="4" width="16" height="16" rx="2"/><path d="M9 9h6v6H9z"/></svg></div>
            <h4>AI 고속 분석</h4><p>Video VLM과 객체 추적 기술로 체류 시간 및 가방 수납 행위를 동시 추적합니다.</p><b>평균 18초 이내 완료</b>
          </div>
          <div className="hstep">
            <div className="hs-top"><span className="code c-mint">STEP 03</span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="3" y="6" width="14" height="14" rx="2"/><path d="M7 3h14v14"/></svg></div>
            <h4>핵심 증거 확인</h4><p>의심 정황이 담긴 3장의 고화질 증거 프레임과 타임라인 요약을 확인합니다.</p><b>3컷 스냅샷 인덱싱</b>
          </div>
          <div className="hstep">
            <div className="hs-top"><span className="code c-mint">STEP 04</span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M5 21V4h11l-2 4 2 4H5"/></svg></div>
            <h4>원클릭 조치</h4><p>경찰 제출용 경위서를 복사하거나 지인/오탐 여부를 간편히 점검 승인합니다.</p><b>112 서식 즉시 인쇄</b>
          </div>
        </div>
      </section>

      <section className="home-sec two">
        <div className="panel hud-card">
          <div className="hud-head">
            <div><span className="eyebrow">SURVEILLANCE HUD PREVIEW</span><h3>점주 친화적 심플 모드 관제 화면</h3></div>
            <span className="live">LIVE PREVIEW</span>
          </div>
          <div className="hud">
            <img src={HUD_IMG} alt="편의점 스낵 매대 CCTV 화면 미리보기" />
            <div className="hud-shade"></div>
            <span className="hud-tl mono"><i className="rec"></i>REC [CAM 02 - 스낵 매대]</span>
            <div className="hud-bot">
              <div className="hud-row">
                <span>타임라인 분석: 의심 구간 1건 매칭됨 · <span className="mono" style={{ color: "var(--mint)" }}>AI FPS 29.8 | 12ms</span></span>
                <span className="mono">10:43:12 / 10:44:05</span>
              </div>
              <div className="hud-track">
                <i style={{ left: 0, width: "38%", background: "var(--mint)" }}></i>
                <i style={{ left: "40%", width: "12%", background: "var(--red)" }}></i>
                <i style={{ left: "70%", width: "5%", background: "var(--amber)" }}></i>
              </div>
            </div>
          </div>
          <p className="hud-note">복잡한 전문 보안 관제 도구의 군더더기를 덜어냈습니다. 스마트폰 및 태블릿에서도 동일한 인터페이스로 원탭 이상 징후 체크가 가능합니다.</p>
        </div>
        <div className="panel faq-card">
          <span className="eyebrow">QUESTIONS &amp; ANSWERS</span>
          <h3>점주님들이 자주 묻는 질문</h3>
          <div className="faq">
            {FAQ.map(([q, a]) => (
              <details key={q}><summary>{q}</summary><p>{a}</p></details>
            ))}
          </div>
        </div>
      </section>

      <section className="home-sec">
        <div className="promo">
          <div>
            <span className="code c-mint">WELCOME PROMOTION</span>
            <h2>지금 바로 우리 매장의 안전을 지켜보세요.<br /><em>첫 분석 3회 무료 체험</em>을 제공합니다.</h2>
            <p>어려운 설치나 장비 구입 없이 가지고 계신 CCTV 파일만으로 오늘 즉시 시작할 수 있습니다.</p>
          </div>
          <button className="btn btn-primary btn-lg glow" type="button" onClick={() => onGo("upload")}>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M5 19c1-4 3-6 6-7l-2-2c3-4 7-6 11-6 0 4-2 8-6 11l-2-2c-1 3-3 5-7 6z"/></svg>
            지금 영상 업로드 시작하기
          </button>
        </div>
      </section>
    </div>
  );
}
