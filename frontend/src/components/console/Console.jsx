import { useCallback, useEffect, useRef, useState } from "react";
import CaseList from "./CaseList.jsx";
import Evidence from "./Evidence.jsx";
import Summary from "./Summary.jsx";
import Decision from "./Decision.jsx";
import AfterPanel from "./AfterPanel.jsx";
import { api, waitReport } from "../../api.js";
import { reportToPanel } from "../../adapt.js";

const DECISIONS = {
  approve: { status: "approved", api: "APPROVED", msg: "승인 완료 — 리포트가 생성되었습니다" },
  reject: { status: "rejected", api: "REJECTED", msg: "오탐으로 처리했습니다" },
  undo: { status: "pending", msg: "다시 확인 필요 상태로 돌렸습니다" },
};

export default function Console({ cases, setCases, curId, onSelect, toast }) {
  const c = cases.find((x) => x.id === curId) ?? cases[0];
  const afterRef = useRef(null);
  const loading = useRef(new Set());
  const [scrollToAfter, setScrollToAfter] = useState(false);
  const [busy, setBusy] = useState(false);

  const patch = useCallback(
    (id, fn) => setCases((prev) => prev.map((x) => (x.id === id ? { ...x, ...fn(x) } : x))),
    [setCases],
  );

  useEffect(() => {
    if (!scrollToAfter) return;
    afterRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    setScrollToAfter(false);
  }, [scrollToAfter]);

  // 승인된 백엔드 사건은 리포트(대응 안내)를 불러온다
  useEffect(() => {
    if (!c || c.source !== "api" || c.status !== "approved" || c.apiReport) return;
    const id = c.id;
    if (loading.current.has(id)) return;
    loading.current.add(id);
    patch(id, () => ({ apiReport: { state: "loading" } }));
    waitReport(id)
      .then((r) => reportToPanel(r))
      .catch((e) => ({ state: "failed", error: e.message }))
      .then((panel) => patch(id, (x) => (x.status === "approved" ? { apiReport: panel } : {})))
      .finally(() => loading.current.delete(id));
  }, [c, patch]);

  if (!c) {
    return (
      <div className="wrap">
        <CaseList cases={cases} curId={null} onSelect={onSelect} />
        <main className="board"><div className="empty">이 영상에서 감지된 의심 사건이 없습니다.</div></main>
      </div>
    );
  }

  const decide = async (act) => {
    const d = DECISIONS[act];
    if (c.source !== "api") {
      patch(c.id, () => ({ status: d.status }));
      toast(d.msg);
      if (act === "approve") setScrollToAfter(true);
      return;
    }
    // 백엔드는 결정을 이력으로 쌓는다. '확인 필요'로 되돌리는 API는 없어 반대 결정으로 바꾼다.
    if (!d.api || busy) return;
    setBusy(true);
    try {
      await api.decide(c.id, d.api);
      patch(c.id, () => ({ status: d.status, apiReport: undefined }));
      toast(act === "approve" ? "승인했습니다 — 대응 안내를 만드는 중입니다" : d.msg);
      if (act === "approve") setScrollToAfter(true);
    } catch (e) {
      toast(`저장하지 못했습니다 — ${e.message}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="wrap">
      <CaseList cases={cases} curId={c.id} onSelect={onSelect} />
      <main className="board">
        <Evidence c={c} />
        <Summary c={c}><Decision c={c} onDecide={decide} busy={busy} /></Summary>
        {c.status === "approved" && <AfterPanel ref={afterRef} c={c} toast={toast} />}
      </main>
    </div>
  );
}
