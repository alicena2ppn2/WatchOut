import { useState } from "react";
import { CamIcon } from "../icons.jsx";
import StatusPill from "./StatusPill.jsx";

const FILTERS = [
  { f: "all", label: "전체" },
  { f: "pending", label: "확인 필요" },
  { f: "approved", label: "승인됨" },
  { f: "rejected", label: "미승인" },
];

const KEY_COLOR = { pending: "var(--amber)", approved: "var(--mint)", rejected: "var(--ink-3)" };

export default function CaseList({ cases, curId, onSelect }) {
  const [filter, setFilter] = useState("all");
  const items = cases
    .filter((c) => filter === "all" || c.status === filter)
    .sort((a, b) => a.prio - b.prio);
  const pending = cases.filter((c) => c.status === "pending").length;

  return (
    <aside>
      <section className="panel">
        <div className="ph">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M4 6h16M4 12h10M4 18h6"/></svg>
          <span>사건 후보<small style={{ display: "block", fontWeight: 500, color: "var(--ink-3)", fontSize: "11.5px" }}>우선순위순</small></span>
          <span className="sub">확인 필요 {pending} / {cases.length}건</span>
        </div>
        <div className="tabs" role="group" aria-label="상태 필터">
          {FILTERS.map((x) => (
            <button key={x.f} type="button" aria-pressed={filter === x.f} onClick={() => setFilter(x.f)}>{x.label}</button>
          ))}
        </div>
      </section>
      <div className="list">
        {items.length ? items.map((c) => (
          <button key={c.id} className="case" type="button" aria-current={c.id === curId} onClick={() => onSelect(c.id)}>
            <div className="row"><StatusPill status={c.status} /><span className="prio">P{c.prio}</span><span className="time">오늘 {c.time}</span></div>
            <h3>{c.title}</h3>
            <p>{c.desc}</p>
            <div className="meta"><CamIcon />{c.camShort}<span className="k" style={{ color: KEY_COLOR[c.status] }}>{c.key}</span></div>
          </button>
        )) : <div className="panel empty">해당 상태의 사건이 없습니다.</div>}
      </div>
    </aside>
  );
}
