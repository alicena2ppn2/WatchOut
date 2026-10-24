import { VERDICT } from "../../data/cases.js";

const Items = ({ list }) =>
  list.length ? list.map((x) => <li key={x}>{x}</li>) : <li style={{ color: "var(--ink-3)" }}>없음</li>;

export default function Summary({ c }) {
  const count = (k) => c.claims.filter((x) => x.v === k).length;
  return (
    <section className="panel">
      <div className="ph">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 8h6M9 12h6M9 16h4"/></svg>
        상황 요약
      </div>
      <div className="sum">
        <div className="box obs">
          <h4><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>관찰된 행동</h4>
          <ul><Items list={c.obs} /></ul>
        </div>
        <div className="box unk">
          <h4><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2"><circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .8-1 1.5v.7M12 17h.01"/></svg>확인 불가</h4>
          <ul><Items list={c.unk} /></ul>
        </div>
        <div className="box verify">
          <h4 style={{ color: "var(--blue)" }}><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2"><path d="M12 3 4 6v6c0 4.5 3.2 8 8 9 4.8-1 8-4.5 8-9V6z"/><path d="m8.5 12 2.5 2.5 4.5-5"/></svg>검증 결과</h4>
          <div className="vbar">
            {["sup", "ref", "und"].map((k) => (
              <span key={k} className={`vchip ${VERDICT[k][1]}`}>{VERDICT[k][0]} <b>{count(k)}</b></span>
            ))}
          </div>
          <div className="claims">
            {c.claims.map((x) => (
              <div key={x.c} className="claim">
                <span className={`pill tag ${VERDICT[x.v][1]}`}>{VERDICT[x.v][0]}</span>
                <div>{x.c}<small>{x.e}</small></div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
