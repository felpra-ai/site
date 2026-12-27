# FELPRA 이용 가이드 (`/guide/`) — 원본과 만드는 법

`https://felpra.ai/guide/` 아래 페이지는 **손으로 고치지 않는다.** 내용은 이 폴더의 데이터에 있고, `build.py` 가 페이지를 만든다.
이 폴더는 밑줄로 시작해서 GitHub Pages(Jekyll)가 게시하지 않는다 — 공개되는 것은 만들어진 `guide/` 뿐이다.

| 파일 | 하는 일 |
|---|---|
| `content.json` | 모든 글(한국어·영어), 메뉴, AI별 카드·절차, 질문 예시, FAQ, 공식 문서 출처와 확인 날짜 |
| `developers.json` | 개발자 화면(`/developers/`)의 글과 메뉴. 글 형식은 `content.json` 과 같다 |
| `check_samples.py` | 개발자 예제를 실제 MCP 로 돌려 본다(무료 호출 약 16회). `dev-samples.yml` 이 예제가 바뀐 push 때 돌린다 |
| `comics.json` | 발행 승인된 인스타툰 회차 목록(지금 0회) |
| `build.py` | 페이지 생성 · `sitemap.xml` 의 가이드 줄 갱신 · 인스타툰 목록 검사 |
| `fonts.py` | 모든 화면이 쓰는 글씨체 선언 `/fonts.css` 를 만든다. 글씨체나 굵기를 바꿀 때만 손으로 돌린다 |
| `check.py` | 공식 문서 링크·기대 문구, MCP 주소의 무료 도구 목록, 스킬 판, 내부 주소 유출 점검 |
| `../.github/workflows/guide-check.yml` | 매주 월 09:17 KST 에 `check.py` 를 돌리고, 확인할 것이 생기면 이슈 하나에 보고를 남긴다 |

## 고치는 순서

1. `content.json` 을 고친다. 글은 `{"ko": "…", "en": "…"}` 짝이다. 한쪽만 쓰면 다른 언어 화면에서 비어 보인다.
2. `python _guide/build.py` — `guide/**/index.html` 과 `sitemap.xml` 이 바뀐다.
3. `python _guide/check.py` — 종료 코드 0 이면 그대로, 1 이면 보고의 🔎 줄을 본다.
4. 바뀐 `guide/`·`sitemap.xml`·`_guide/` 를 같이 커밋한다(`build.py --check` 가 낡은 페이지를 잡는다).

공통 값은 `content.json` 의 `site` 한 곳에만 둔다 — MCP 주소(`mcp_url`), 무료 한도(`free_daily`·`free_minute`),
무료 도구 수(`free_tools`), 마지막 확인 날짜(`verified_on`). 글 안에서는 `{mcp_url}`·`{free_daily}`·`{free_minute}`·
`{free_tools}`·`{verified_on}` 로 쓴다. 요금·한도의 정본은 `pricing.html`(`https://felpra.ai/pricing`) 이고, 바뀌면 이 값과 FAQ 를 같이 고친다.
스킬 판·갱신일·sha256 은 `skill/index.html` 의 `data-skill` 값을 그대로 읽는다(가이드에 따로 적지 않는다).

## 공식 문서 확인 규칙

- 각 AI 페이지의 `sources` 에 근거 문서를 적는다: `url`, `title`, `checked`(직접 읽은 날짜), `expect`(그 문서에 있어야 할 문구).
- 페이지 머리의 배지는 `verified` 에서 나온다: `docs` = 공식 문서를 읽은 날짜, `live` = FELPRA 를 실제로 붙여 도구 호출까지 본 날짜.
  `live: false` 면 "실제 계정 연결은 아직 확인 전 · 공식 문서 기준" 배지가 뜬다. **실제로 붙여 보지 않은 서비스에 `live` 를 넣지 않는다.**
- 문서에 없는 메뉴 이름·버튼·조건을 지어내지 않는다. 문서가 말하지 않는 것(예: 요금제별 지원)은 "공식 문서에 안내 없음" 으로 쓴다.
- `check.py` 가 🔎 를 내면 그 문서를 다시 읽고, 절차가 바뀌었으면 `content.json` 을 고친 뒤 `checked` 날짜를 바꾼다.
  ❔(자동 요청 차단)는 고장이 아니다 — 손으로 열어 본다.

## 새 AI 추가

1. `nav` 에 `{"slug": "<이름>", "label": {...}}` 를 넣는다(메뉴 순서 = 배열 순서).
2. `pages["<이름>"]` 를 만든다 — 기존 AI 페이지 하나를 복사해 `card`(시작하기 화면의 카드), `blocks`, `sources`, `verified` 를 채운다.
3. 시작하기 화면의 카드는 `card` 가 있는 페이지에서 자동으로 생긴다. 로고 대신 글자 배지(`mark`)를 쓴다 — 상표 사용 허락 없이 회사 로고를 넣지 않는다.
4. 인스타툰을 붙일 수 있게 하려면 `build.py` 의 `GUIDE_SLUGS` 에도 넣는다.

## 개발자 화면 (`/developers/`)

- 글은 `developers.json`, 예제 코드는 `developers/samples/` 가 정본이다. 페이지의 코드 칸은 `build.py` 가 그 파일을 그대로 싣는다.
- `pickle-mini-app/felpra_client.py` 는 사본이다 — `samples/felpra_client.py` 를 고치고 `build.py` 를 돌린다.
- 화면 그림(`images/dev/`)과 관계 표의 숫자에는 조회 날짜가 적혀 있다. 다시 받으면 날짜도 같이 고친다.
- 첫 화면 `#beyond` 의 링크 숫자도 같은 날 조회한 값이다(`index.html`).

## 인스타툰 (콘텐츠 스튜디오 → 사이트)

- **발행 승인된 회차만 이 레포에 들어온다.** 초안·검토 중인 이미지는 넣지 않는다 — `guide/comics/` 아래 파일은 링크가 없어도 누구나 받는다.
- 스튜디오 주소(내부 관리 화면, localhost·LAN 주소, 프로젝트 경로)는 어디에도 적지 않는다. `build.py` 가 그런 문자열이 든 회차를 거부한다.
- 회차 ↔ 가이드: 1화 → `chatgpt`, 2화 → `claude`, 3화 → `gemini`, 4화 → `grok`, 5화 → `skills`.
- 이미지는 `guide/comics/<회차 id>/<쪽>.png`(스튜디오 내보내기 1080×1920 그대로 — 가능하면 WebP·PNG 압축) 에 두고, `comics.json` 에 한 줄:

```json
{
  "id": "ep1-ko",
  "guide": "chatgpt",
  "lang": "ko",
  "title": "1화 · ChatGPT — 그 답 몇 시 기준이야?",
  "status": "published",
  "approved_at": "2026-12-28T10:00:00+09:00",
  "pages": [
    {"src": "/guide/comics/ep1-ko/01.png", "alt": "첫 장면을 글로 옮긴 설명", "text": "(선택) 그 쪽의 대사"}
  ]
}
```

- 한국어·영어는 회차를 따로 둔다(`lang`). 한 언어만 있으면 다른 언어 화면에서는 인스타툰 칸이 숨는다.
- `alt` 는 필수다 — 이미지가 안 보여도 글로 내용을 따라갈 수 있어야 한다. 가이드 본문 글이 정본이고, 인스타툰은 같은 내용을 보여 주는 보조다.
- 회차가 하나라도 있으면 그 가이드 페이지에 뷰어가 생기고, `/guide/instagram/` 모음 페이지와 메뉴 항목이 생긴다(없으면 메뉴에도 없다).
- 거부되는 경우: `status` 가 `published` 가 아님 · `approved_at` 없음 · 이미지가 `/guide/comics/` 밖이거나 없음 · `alt` 없음 ·
  내부 주소 포함 · `comics.json` 에 없는 파일이 `guide/comics/` 에 있음.
- 자동 반영: 스튜디오가 승인 시 위 형식의 이미지와 한 줄을 만들어 이 레포에 커밋하면 된다(그 뒤 `python _guide/build.py`).
  스튜디오 쪽 내보내기는 아직 연결되지 않았다 — 연결 전에는 위 절차를 손으로 한다.

## 측정

- felpra.ai 는 개인정보 처리방침 08 에 따라 쿠키·분석·추적 스크립트를 쓰지 않는다. 그래서 가이드도 **아무것도 보내지 않는다.**
- 대신 행동 지점에 표지를 달아 두었다: `data-evt` = `guide_view`·`ai_select`·`mcp_copy`·`skill_download`·`question_copy`·
  `example_copy`·`comic_view`·`blog_visit`·`youtube_visit`. 일어난 일은 브라우저 안 `window.felpraGuideEvents` 와
  `felpra:guide` 이벤트로만 남는다. 분석 도구를 붙이려면 처리방침을 먼저 고친 뒤 그 이벤트를 받아 보내면 된다.
- **주소 복사는 연결 성공이 아니다.** 실제 연결·호출 수는 api.felpra.ai 쪽 원장이 따로 센다.

## SEO

- 페이지마다 고유 주소·제목·설명·OG·canonical, 구조화 데이터(BreadcrumbList + HowTo / FAQPage / CollectionPage / TechArticle).
- 한국어·영어가 같은 주소에 함께 있다(사이트 전체 방식 — `?lang=` 로 바꾼다). 언어별 주소가 따로 없으므로 `hreflang` 대체 주소는 넣지 않는다.
  자바스크립트 없이 읽으면 한국어로 보인다.
- `sitemap.xml` 의 `/guide/` 줄은 `build.py` 가 다시 쓴다(다른 줄은 건드리지 않는다).

## 공통 머리·바닥

머리 메뉴·바닥·언어 전환은 `index.html` 의 `oqz:*` 블록을 그대로 복사한다. 메뉴를 바꾸려면 `index.html` 을 고친 뒤
다른 페이지와 블로그의 메뉴를 맞추고 `python _guide/build.py` 를 다시 돌린다. 어긋나면 올리기 전 검사가 막는다.
