from pathlib import Path
import hashlib
import json

ROOT = Path.cwd()

settings = json.loads(
    (ROOT / "evaluation/soobin/inputs/settings.json")
    .read_text(encoding="utf-8")
)

targets = settings["protocol"]["prompt_sha256"]

prompt_dir = ROOT / "VLM/prompts"

files = [
    p for p in prompt_dir.rglob("*.txt")
    if "b4" in p.name.lower() or "b5" in p.name.lower()
]

print("=" * 80)
print("최종 추론 당시 기록된 SHA256")
print("=" * 80)

for name, sha in targets.items():
    print(f"{name}: {sha}")

for path in sorted(files):

    raw = path.read_bytes()
    text = path.read_text(encoding="utf-8-sig")

    variants = {
        "원본 파일": raw,
        "UTF-8 문자열": text.encode("utf-8"),
        "strip 적용": text.strip().encode("utf-8"),
        "rstrip 적용": text.rstrip().encode("utf-8"),
        "끝 줄바꿈 1개":
            (text.strip() + "\n").encode("utf-8"),
        "CRLF 줄바꿈":
            text.replace("\n", "\r\n").encode("utf-8"),
        "CRLF + strip":
            text.strip().replace("\n", "\r\n").encode("utf-8"),
    }

    print("\n" + "=" * 80)
    print("파일:", path.relative_to(ROOT))
    print("파일 크기:", len(raw), "bytes")
    print("=" * 80)

    matched = False

    for method, content in variants.items():

        sha = hashlib.sha256(content).hexdigest()

        match = [
            name for name, target in targets.items()
            if sha == target
        ]

        print(f"\n{method}")
        print("SHA:", sha)

        if match:
            print("결과: 일치", match)
            matched = True
        else:
            print("결과: 불일치")

    if matched:
        print("\n[최종 결과] 일치하는 해시 계산 방식 발견")
    else:
        print("\n[최종 결과] 모든 계산 방식 불일치")

print("\n===== 검증 완료 =====")