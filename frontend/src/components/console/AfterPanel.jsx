import { forwardRef } from "react";
import { SOURCES, STEPS } from "../../data/cases.js";

const reportText = (r) =>
  `[112 상황실 피해 접수 경위 요약]\n발생 매장: ${r.store}\n발생 시각: ${r.when}\n피의자 인상: ${r.who}\n피해 품목: ${r.item}\n사건 내용: ${r.body}`;

const AfterPanel = forwardRef(function AfterPanel({ c, toast }, ref) {
  const r = c.report;
  const sources = [
    { n: "E1", t: `${c.cam} 영상 ${c.range[0]}~${c.range[1]} · 근거 프레임 ${c.frames.length}장`, k: "사건 증거" },
    ...SOURCES,
  ];

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(reportText(r));
      toast("경위 요약을 복사했습니다");
    } catch {
      toast("복사에 실패했습니다");
    }
  };

  return (
    <section className="after" ref={ref}>
      <div className="report">
        <div className="rh">
          <span>✨ 112 신고용 경위 요약</span>
          <button type="button" className="btn btn-soft btn-sm" onClick={copy}>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V4H4v12h4"/></svg>복사
          </button>
        </div>
        <dl className="kv">
          <dt>발생 매장</dt><dd>{r.store}</dd>
          <dt>발생 시각</dt><dd>{r.when}</dd>
          <dt>피의자 인상</dt><dd>{r.who}</dd>
          <dt>피해 품목</dt><dd>{r.item}</dd>
        </dl>
        <p className="body">{r.body}</p>
      </div>

      <div className="alert">
        <b>현장에서 직접 붙잡지 마세요</b>
        <p>시비나 폭행 분쟁으로 번질 수 있습니다. 증거 영상을 확보한 뒤 112에 출동을 요청하는 것이 가장 안전합니다.</p>
      </div>

      <span className="sum-label">다음 할 일</span>
      <ol className="steps">
        {STEPS.map((s) => <li key={s.t}><b>{s.t}</b><span>{s.d}</span></li>)}
      </ol>

      <span className="sum-label">출처</span>
      <div className="sources">
        {sources.map((s) => (
          <div key={s.n} className="src"><span className="n">{s.n}</span>{s.t}<span className="k">{s.k}</span></div>
        ))}
      </div>
    </section>
  );
});

export default AfterPanel;
