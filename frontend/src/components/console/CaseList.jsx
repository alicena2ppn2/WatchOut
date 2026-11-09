import { useState } from "react";
import StatusPill from "./StatusPill.jsx";

const FILTERS = [
  { f: "all", label: "전체" },
  { f: "pending", label: "확인 필요" },
  { f: "approved", label: "승인됨" },
  { f: "rejected", label: "미승인" },
];

const PRIO = { 1: ["긴급", "prio-high"], 2: ["높음", "prio-mid"] };

export default function CaseList({ cases, curId, onSelect }) {
  const [filter, setFilter] = useState("all");
  const items = cases
    .filter((c) => filter === "all" || c.status === filter)
    .sort((a, b) => a.prio - b.prio);
  const pending = cases.filter((c) => c.status === "pending").length;

  return (
    <aside>
      <div className="list-head">
        <h2>사건 후보</h2>
        <span>확인 필요 <b>{pending}</b> / {cases.length}건</span>
      </div>
      <div className="tabs" role="group" aria-label="상태 필터">
        {FILTERS.map((x) => (
          <button key={x.f} type="button" aria-pressed={filter === x.f} onClick={() => setFilter(x.f)}>{x.label}</button>
        ))}
      </div>
      <div className="list">
        {items.length ? items.map((c) => {
          const [pl, pc] = PRIO[c.prio] || ["보통", "prio-low"];
          return (
            <button key={c.id} className="case" type="button" aria-current={c.id === curId} onClick={() => onSelect(c.id)}>
              <div className="row"><span className={`prio ${pc}`}>{pl}</span><StatusPill status={c.status} /></div>
              <h3>{c.title}</h3>
              <p>{c.camShort} · {c.timeLabel ?? `오늘 ${c.time}`}</p>
            </button>
          );
        }) : <div className="empty">해당 상태의 사건이 없습니다.</div>}
      </div>
    </aside>
  );
}
