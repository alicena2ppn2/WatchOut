import StatusPill from "./StatusPill.jsx";

export default function Decision({ c, onDecide }) {
  if (c.status === "pending") {
    return (
      <section className="panel">
        <div className="decide">
          <div className="t"><b>점주 검토 및 결정</b><span>승인하면 112 접수용 경위서와 대응 안내가 자동 생성됩니다.</span></div>
          <button className="btn btn-ghost" type="button" onClick={() => onDecide("reject")}>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="12" cy="12" r="9"/><path d="m9 9 6 6m0-6-6 6"/></svg>미승인
          </button>
          <button className="btn btn-primary" type="button" onClick={() => onDecide("approve")}>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4"><circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/></svg>승인하고 리포트 생성
          </button>
        </div>
      </section>
    );
  }

  const undo = <button className="btn btn-ghost" type="button" onClick={() => onDecide("undo")}>결정 취소</button>;

  return (
    <section className="panel">
      {c.status === "approved" ? (
        <div className="decide">
          <div className="decided"><StatusPill status="approved" /> 점주 승인 완료 · 리포트가 생성되었습니다.</div>
          <div style={{ flex: 1 }}></div>
          {undo}
        </div>
      ) : (
        <div className="rejected-note">
          <StatusPill status="rejected" /> 미승인(오탐/정상 거래)으로 처리되었습니다. 리포트는 생성되지 않습니다.
          <div style={{ flex: 1 }}></div>
          {undo}
        </div>
      )}
    </section>
  );
}
