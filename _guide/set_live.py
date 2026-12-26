"""방송을 새로 만들었을 때 /live/ 와 /start/ 의 방송 번호를 한 번에 바꾼다.  쓰기: python3 _guide/set_live.py <세로 방송 번호> <가로 방송 번호>"""
import pathlib, re, sys

SITE = pathlib.Path(__file__).resolve().parent.parent
if len(sys.argv) != 3 or not all(re.fullmatch(r"[\w-]{11}", v) for v in sys.argv[1:]) or sys.argv[1] == sys.argv[2]:
    sys.exit(__doc__)
IDS = {"tall": sys.argv[1], "wide": sys.argv[2]}
for page, jumps in (("live/index.html", 1), ("start/index.html", 0)):
    path = SITE / page
    text = path.read_text(encoding="utf-8")
    for kind, vid in IDS.items():
        text, n = re.subn(rf'(data-live="{kind}" href="https://www\.youtube\.com/watch\?v=)[\w-]+', rf"\g<1>{vid}", text)
        if n != 1:
            sys.exit(f"{page}: {kind} 링크가 {n}개입니다(1개여야 함). 아무것도 바꾸지 않았습니다.")
    text, n = re.subn(r"(location\.replace\('https://www\.youtube\.com/watch\?v=)[\w-]+", rf"\g<1>{IDS['wide']}", text)
    if n != jumps:
        sys.exit(f"{page}: 컴퓨터를 바로 보내는 줄이 {n}개입니다({jumps}개여야 함).")
    path.write_text(text, encoding="utf-8")
    print(f"{page}: 세로 {IDS['tall']} · 가로 {IDS['wide']}")
