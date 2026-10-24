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
    <section className="panel after" ref={ref}>
      <div className="ph">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M12 3 4 6v6c0 4.5 3.2 8 8 9 4.8-1 8-4.5 8-9V6z"/></svg>
        대응 안내 · 출처 · 리포트
        <span className="sub">승인 후 생성됨</span>
      </div>
      <div className="after-body">
        <div className="alert">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M12 3 4 6v6c0 4.5 3.2 8 8 9 4.8-1 8-4.5 8-9V6z"/><path d="M12 8v5M12 16h.01"/></svg>
          <div><b>점주 현장 안전 수칙</b><p>피의자를 현장에서 직접 무리하게 붙잡을 경우 불필요한 시비나 폭행 분쟁이 발생할 수 있습니다. 증거 영상을 확보한 후 112 신고를 통해 경찰관 출동을 요청하는 것이 가장 안전합니다.</p></div>
        </div>

        <div className="subh">대응 안내</div>
        <ol className="steps">
          {STEPS.map((s) => <li key={s.t}><b>{s.t}</b><span>{s.d}</span></li>)}
        </ol>

        <div className="subh">출처</div>
        <div className="sources">
          {sources.map((s) => (
            <div key={s.n} className="src"><span className="n">{s.n}</span>{s.t}<span className="k">{s.k}</span></div>
          ))}
        </div>

        <div className="report">
          <div className="rh">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M14 3H6v18h12V7z"/><path d="M14 3v4h4M9 13h6M9 17h4"/></svg>
            [자동 작성] 112 상황실 피해 접수 경위 요약
            <div className="acts">
              <button type="button" onClick={copy}>
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V4H4v12h4"/></svg>내용 복사
              </button>
            </div>
          </div>
          <dl className="kv">
            <dt>발생 매장:</dt><dd>{r.store}</dd>
            <dt>발생 시각:</dt><dd>{r.when}</dd>
            <dt>피의자 인상:</dt><dd>{r.who}</dd>
            <dt>피해 품목:</dt><dd>{r.item}</dd>
          </dl>
          <div className="body"><b>사건 내용:</b> {r.body}</div>
        </div>
      </div>
    </section>
  );
});

export default AfterPanel;
