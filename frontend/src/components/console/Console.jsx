import { useEffect, useRef, useState } from "react";
import CaseList from "./CaseList.jsx";
import Evidence from "./Evidence.jsx";
import Summary from "./Summary.jsx";
import Decision from "./Decision.jsx";
import AfterPanel from "./AfterPanel.jsx";

const DECISIONS = {
  approve: { status: "approved", msg: "승인 완료 — 리포트가 생성되었습니다" },
  reject: { status: "rejected", msg: "오탐으로 처리했습니다" },
  undo: { status: "pending", msg: "다시 확인 필요 상태로 돌렸습니다" },
};

export default function Console({ cases, setCases, curId, onSelect, toast }) {
  const c = cases.find((x) => x.id === curId);
  const afterRef = useRef(null);
  const [scrollToAfter, setScrollToAfter] = useState(false);

  useEffect(() => {
    if (!scrollToAfter) return;
    afterRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    setScrollToAfter(false);
  }, [scrollToAfter]);

  const decide = (act) => {
    const d = DECISIONS[act];
    setCases((prev) => prev.map((x) => (x.id === curId ? { ...x, status: d.status } : x)));
    toast(d.msg);
    if (act === "approve") setScrollToAfter(true);
  };

  return (
    <div className="wrap">
      <CaseList cases={cases} curId={curId} onSelect={onSelect} />
      <main className="board">
        <Evidence c={c} />
        <Summary c={c}><Decision c={c} onDecide={decide} /></Summary>
        {c.status === "approved" && <AfterPanel ref={afterRef} c={c} toast={toast} />}
      </main>
    </div>
  );
}
