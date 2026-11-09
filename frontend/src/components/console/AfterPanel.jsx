import { forwardRef } from "react";
import { SOURCES, STEPS } from "../../data/cases.js";

const reportText = (r) =>
  `[112 상황실 피해 접수 경위 요약]\n발생 매장: ${r.store}\n발생 시각: ${r.when}\n피의자 인상: ${r.who}\n피해 품목: ${r.item}\n사건 내용: ${r.body}`;

// 백엔드에는 112 경위 요약이 아직 없어 확인된 정보(시각·카메라·사건 요약)만 담는다
const apiReportText = (c) =>
  `[112 상황실 피해 접수 경위 요약]\n발생 시각: ${c.range[0]} ~ ${c.range[1]} (${c.clockNote})\n카메라: ${c.cam}\n사건 내용: ${c.desc}`;

const SafetyAlert = () => (
  <div className="alert">
    <b>현장에서 직접 붙잡지 마세요</b>
    <p>시비나 폭행 분쟁으로 번질 수 있습니다. 증거 영상을 확보한 뒤 112에 출동을 요청하는 것이 가장 안전합니다.</p>
  </div>
);

const CopyButton = ({ onClick }) => (
  <button type="button" className="btn btn-soft btn-sm" onClick={onClick}>
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V4H4v12h4"/></svg>복사
  </button>
);

const Sources = ({ list }) => (
  <>
    <span className="sum-label">출처</span>
    <div className="sources">
      {list.map((s) => (
        <div key={s.n} className="src"><span className="n">{s.n}</span>{s.t}<span className="k">{s.k}</span></div>
      ))}
    </div>
  </>
);

function ApiGuidance({ rep }) {
  if (!rep || rep.state === "loading") return <p className="notice">대응 안내를 만드는 중입니다…</p>;
  if (rep.state === "failed") return <p className="notice warn">대응 안내를 만들지 못했습니다 — {rep.error || "알 수 없는 오류"}</p>;
  return (
    <>
      {rep.warnings.length > 0 && (
        <div className="notice warn">
          <b>주의</b>
          <ul>{rep.warnings.map((w) => <li key={w}>{w}</li>)}</ul>
        </div>
      )}
      <span className="sum-label">다음 할 일</span>
      {rep.notFound || rep.guidance.length === 0 ? (
        <p className="notice">관련 안내를 찾지 못했습니다.</p>
      ) : (
        <ol className="steps">
          {rep.guidance.map((g) => (
            <li key={g.text}><span>{g.text}{g.refs.length > 0 && ` [${g.refs.join(", ")}]`}</span></li>
          ))}
        </ol>
      )}
    </>
  );
}

const AfterPanel = forwardRef(function AfterPanel({ c, toast }, ref) {
  const fromApi = c.source === "api";
  const evidence = { n: "E1", t: `${c.cam} 영상 ${c.range[0]}~${c.range[1]} · 근거 프레임 ${c.frames.length}장`, k: "사건 증거" };
  const r = c.report;

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(fromApi ? apiReportText(c) : reportText(r));
      toast("경위 요약을 복사했습니다");
    } catch {
      toast("복사에 실패했습니다");
    }
  };

  if (fromApi) {
    const rep = c.apiReport;
    return (
      <section className="after" ref={ref}>
        <div className="report">
          <div className="rh">
            <span>✨ 112 신고용 경위 요약</span>
            <CopyButton onClick={copy} />
          </div>
          <dl className="kv">
            <dt>발생 시각</dt><dd>{c.range[0]} ~ {c.range[1]} ({c.clockNote})</dd>
            <dt>카메라</dt><dd>{c.cam}</dd>
          </dl>
          <p className="body">{c.desc}</p>
          <p className="notice">인상착의·피해 품목이 담긴 경위 요약 자동 작성은 준비 중입니다.</p>
        </div>
        <SafetyAlert />
        <ApiGuidance rep={rep} />
        <Sources list={[evidence, ...(rep?.state === "ready" ? rep.sources : [])]} />
      </section>
    );
  }

  return (
    <section className="after" ref={ref}>
      <div className="report">
        <div className="rh">
          <span>✨ 112 신고용 경위 요약</span>
          <CopyButton onClick={copy} />
        </div>
        <dl className="kv">
          <dt>발생 매장</dt><dd>{r.store}</dd>
          <dt>발생 시각</dt><dd>{r.when}</dd>
          <dt>피의자 인상</dt><dd>{r.who}</dd>
          <dt>피해 품목</dt><dd>{r.item}</dd>
        </dl>
        <p className="body">{r.body}</p>
      </div>

      <SafetyAlert />

      <span className="sum-label">다음 할 일</span>
      <ol className="steps">
        {STEPS.map((s) => <li key={s.t}><b>{s.t}</b><span>{s.d}</span></li>)}
      </ol>

      <Sources list={[evidence, ...SOURCES]} />
    </section>
  );
});

export default AfterPanel;
