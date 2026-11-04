export default function Decision({ c, onDecide }) {
  if (c.status === "pending") {
    return (
      <div className="decide">
        <div className="action-bar">
          <button className="btn btn-approve" type="button" onClick={() => onDecide("approve")}>사건 승인</button>
          <button className="btn btn-deny" type="button" onClick={() => onDecide("reject")}>오탐 처리</button>
        </div>
        <p className="hint">승인하면 112 신고용 경위 요약과 대응 안내가 만들어집니다.</p>
      </div>
    );
  }

  const approved = c.status === "approved";
  return (
    <div className={`decided ${approved ? "ok" : "no"}`}>
      <span>{approved ? "승인 완료 · 리포트가 생성되었습니다" : "오탐(정상 거래)으로 처리되었습니다"}</span>
      <button className="link" type="button" onClick={() => onDecide("undo")}>결정 취소</button>
    </div>
  );
}
