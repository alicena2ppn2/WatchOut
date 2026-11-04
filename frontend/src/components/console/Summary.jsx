import { VERDICT } from "../../data/cases.js";

const Items = ({ list }) =>
  list.length ? list.map((x) => <li key={x}>{x}</li>) : <li className="none">없음</li>;

// 지지/반박/판단 불가 개수로 한 줄 결론을 만든다
function verdictOf(claims) {
  const n = (k) => claims.filter((x) => x.v === k).length;
  if (n("sup") >= 2 && n("ref") <= 1) return ["의심 정황이 뒷받침됩니다", "v-sup"];
  if (n("sup") === 0 || n("ref") > n("sup")) return ["의심 근거가 약합니다", "v-ref"];
  return ["추가 확인이 필요합니다", "v-und"];
}

export default function Summary({ c, children }) {
  const [headline, tone] = verdictOf(c.claims);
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
          <div className="claims">
            {c.claims.map((x) => (
              <div key={x.c} className="claim">
                <span className={`tag ${VERDICT[x.v][1]}`}>{VERDICT[x.v][0]}</span>
                <div>{x.c}<small>{x.e}</small></div>
              </div>
            ))}
          </div>
        </div>
        {children}
      </div>
    </section>
  );
}
