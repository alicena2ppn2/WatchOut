import { VERDICT } from "../../data/cases.js";

const Items = ({ list }) =>
  list.length ? list.map((x) => <li key={x}>{x}</li>) : <li className="none">없음</li>;

// 데모 데이터: 지지/반박/판단 불가 개수로 한 줄 결론을 만든다
function verdictOf(claims) {
  const n = (k) => claims.filter((x) => x.v === k).length;
  if (n("sup") >= 2 && n("ref") <= 1) return ["의심 정황이 뒷받침됩니다", "v-sup"];
  if (n("sup") === 0 || n("ref") > n("sup")) return ["의심 근거가 약합니다", "v-ref"];
  return ["추가 확인이 필요합니다", "v-und"];
}

// 백엔드 결과: 사건 종합 판정(verification_status)을 그대로 쓴다
const STATUS_HEADLINE = {
  SUPPORTED: ["의심 정황이 뒷받침됩니다", "v-sup"],
  CONTRADICTED: ["의심 근거가 약합니다", "v-ref"],
  INSUFFICIENT: ["추가 확인이 필요합니다", "v-und"],
  PENDING: ["근거 검증 전입니다", "v-pend"],
};

export default function Summary({ c, children }) {
  const [headline, tone] = c.verification
    ? STATUS_HEADLINE[c.verification.status] ?? STATUS_HEADLINE.PENDING
    : verdictOf(c.claims);
  return (
    <section className="sum">
      <div>
        <span className="sum-label">관찰된 행동</span>
        <ul className="sum-list"><Items list={c.obs} /></ul>
        <span className="sum-label">영상으로 확인할 수 없는 내용</span>
        <ul className="sum-list muted"><Items list={c.unk} /></ul>
      </div>
      <div>
        <span className="sum-label">검증 결과</span>
        <div className={`result-box ${tone}`}>
          <h3>{headline}</h3>
          {c.verification?.reason && <p className="reason">{c.verification.reason}</p>}
          <div className="claims">
            {c.claims.map((x, i) => (
              <div key={`${i}-${x.c}`} className="claim">
                <span className={`tag ${VERDICT[x.v][1]}`}>{VERDICT[x.v][0]}</span>
                <div>{x.c}{x.e && <small>{x.e}</small>}</div>
              </div>
            ))}
          </div>
        </div>
        {children}
      </div>
    </section>
  );
}
