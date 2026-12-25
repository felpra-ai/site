#!/usr/bin/env python3
"""글씨체 선언(/fonts.css)을 만든다. 굵기나 글씨체를 바꿀 때만 손으로 돌린다: python3 _guide/fonts.py

fonts.bunny.net 의 모음 CSS 에는 한글 조각마다의 글자 범위(unicode-range)가 없어, 브라우저가 맞는 조각을 찾을 때까지
하나씩 받아 본다(첫 화면 한국어 2.8MB). 같은 파일을 그대로 쓰되 범위를 적어 주면 필요한 조각만 받는다(0.6MB).
범위는 글씨체를 조각낸 fontsource 의 표에서 읽는다.
"""
import json
import pathlib
import re
import urllib.request

FAMILIES = [("ibm-plex-sans-kr", "IBM Plex Sans KR", (400, 500, 600)), ("noto-serif-kr", "Noto Serif KR", (600,))]  # 블로그와 같은 글씨체·굵기
SKIP = {"cyrillic", "cyrillic-ext", "vietnamese", "greek", "greek-ext"}
OUT = pathlib.Path(__file__).resolve().parent.parent / "fonts.css"


def main() -> None:
    out = ["/* 만든 파일 — 직접 고치지 않는다. python3 _guide/fonts.py */"]
    for fid, name, weights in FAMILIES:
        req = urllib.request.Request(f"https://api.fontsource.org/v1/fonts/{fid}", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            ranges = json.load(r)["unicodeRange"]
        if fid.endswith("-kr") and len(ranges) < 50:
            raise SystemExit(f"{fid}: 글자 범위표가 비었습니다")
        # 같은 조각의 굵기끼리 붙여 둔다. 긴 범위 글자가 바로 옆에서 되풀이돼야 압축이 잘 된다.
        for key, span in ranges.items():
            piece = key.strip("[]")
            if piece in SKIP:
                continue
            span = re.sub(r"\s+", "", span).upper()
            out += [f"@font-face{{font-family:'{name}';font-weight:{w};font-display:swap;"
                    f"src:url(https://fonts.bunny.net/{fid}/files/{fid}-{piece}-{w}-normal.woff2) format('woff2');"
                    f"unicode-range:{span}}}" for w in weights]
    OUT.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    print(f"{OUT.name}: {len(out) - 1}개")


if __name__ == "__main__":
    main()
