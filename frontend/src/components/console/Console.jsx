import { useEffect, useRef, useState } from "react";
import CaseList from "./CaseList.jsx";
import Evidence from "./Evidence.jsx";
import Summary from "./Summary.jsx";
import Decision from "./Decision.jsx";
import AfterPanel from "./AfterPanel.jsx";

const DECISIONS = {
  approve: { status: "approved", key: "리포트 생성됨", msg: "승인 완료 — 리포트가 생성되었습니다" },
  reject: { status: "rejected", key: "미승인", msg: "미승인으로 처리했습니다" },
  undo: { status: "pending", key: "재검토", msg: "다시 확인 필요 상태로 돌렸습니다" },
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
    setCases((prev) => prev.map((x) => (x.id === curId ? { ...x, status: d.status, key: d.key } : x)));
    toast(d.msg);
    if (act === "approve") setScrollToAfter(true);
  };

  return (
    <div className="wrap">
      <CaseList cases={cases} curId={curId} onSelect={onSelect} />
      <main>
        <Evidence c={c} />
        <Summary c={c} />
        <Decision c={c} onDecide={decide} />
        {c.status === "approved" && <AfterPanel ref={afterRef} c={c} toast={toast} />}
      </main>
    </div>
  );
}
