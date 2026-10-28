"""주장별 검증 결과 → 사건 종합 판정

TODO(팀 합의): 아래 종합 규칙은 임시안이다.
- 반박(CONTRADICTED)이 하나라도 있으면 CONTRADICTED
- 아니고 판단 불가(INSUFFICIENT)가 하나라도 있으면 INSUFFICIENT
- 모두 지지(SUPPORTED)면 SUPPORTED
- 검증할 주장이 없으면 INSUFFICIENT
"""
from app.ai.interfaces import ClaimVerdict


def aggregate(verdicts: list[ClaimVerdict]) -> tuple[str, str]:
    if not verdicts:
        return "INSUFFICIENT", "검증할 주장이 없음"
    values = {v.verdict for v in verdicts}
    if "CONTRADICTED" in values:
        bad = [v.claim_id for v in verdicts if v.verdict == "CONTRADICTED"]
        return "CONTRADICTED", f"반박된 주장: {', '.join(bad)}"
    if "INSUFFICIENT" in values:
        unk = [v.claim_id for v in verdicts if v.verdict == "INSUFFICIENT"]
        return "INSUFFICIENT", f"판단 불가 주장: {', '.join(unk)} — 추가 확인 필요"
    return "SUPPORTED", "모든 주장이 근거 프레임과 일치"
