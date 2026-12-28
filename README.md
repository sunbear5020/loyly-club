# 더 로일리 사우나 가이드 (THE LÖYLY SAUNA GUIDE)

`https://theloyly.kr/` (구 `https://sunbear5020.github.io/loyly-club/` — 커스텀 도메인 연결 후 새 주소로 301 리다이렉트) — GitHub Pages(`gh-pages` 브랜치, `CNAME` = `theloyly.kr`)로 배포하는 정적 사이트입니다.
이전 이름 **뢰일리 클럽(LÖYLY CLUB)** 을 대표 브랜드로 이어 가며, **사우나 저널 + 전국·해외 사우나 지도 153곳 + LÖYLY SCENT TABLE(향기 원소표 20종) + 소개**를 담은 매거진형 웹 저널입니다.
2026-12 리디자인은 Oo La Lab(`oola-lab.com/pages/chemistry-of-oo`) 스타일을 따릅니다 — 화이트 바 · 다크 `#0F0F0E` 히어로/매니페스토 · 직교 그리드와 레지스트레이션 크로스 · Anton(초고굵기) + Barlow Condensed Italic(얇은 이탤릭) · 인터랙티브 향기 원소표.

- 브랜드 표기: `더 로일리 사우나 가이드 | THE LÖYLY SAUNA GUIDE` (SEO alternateName·keywords 에 옛 표기 `더 뢰일리 사우나 가이드` 도 함께 유지 — `뢰일리 클럽`, `뢰일리클럽`, `뢰일리`, `로일리 클럽`, `로일리클럽`, `로일리`, `LÖYLY`, `사우나 추천`, `프라이빗 사우나`)
- 저널 연재 주기: **매일 오전 9시 · 오후 5시 (하루 2편)** — 스케줄러 기준 09:00 · 17:00
- 예약 연결: 자체 예약 시스템 없이 각 시설의 **네이버 예약·공식 예약 페이지로 바로 연결** (지도 카드·목록·홈 바둑판 타일)

## 구조

```
projects/loyly-club-web/
├─ build.py                 # 정적 HTML·sitemap·rss·robots·OG·서브셋 서체 생성기
├─ tools/
│  ├─ sync_from_miniapp.py  # 미니앱(index.html) → data/*.json + assets/images 동기화
│  ├─ optimize_images.py    # 120KB 초과 JPEG 용량 다듬기(선택)
│  ├─ verify_oola.py        # Playwright 검증(데스크톱 1440×900 · 모바일 390×844 · 향기 원소 클릭)
│  ├─ verify_guides.py      # SEO 가이드 2종·향 블렌더·헤더 검증(1920/1440/390 · JS 꺼짐 · 스크린샷)
│  ├─ moderate_comments.py  # GitHub Discussions 댓글 자동 검열·삭제(GraphQL deleteDiscussionComment)
│  ├─ test_moderate_comments.py # 검열 단위 테스트 (python3 -m unittest discover -s tools)
│  ├─ test_monetization.py  # 광고·제휴 슬롯 안전장치·법적 페이지 단위 테스트
│  ├─ ads.txt.template      # 애드센스 승인 후 루트 ads.txt 로 복사할 안내 템플릿(자리표시자만 있음)
│  └─ setup_giscus.py       # giscus repoId/categoryId 조회·data/site.json 기록 도우미
├─ tools/github-workflows/moderate-comments.yml  # GitHub Actions 워크플로 템플릿 — .github/workflows/ 로 1회 복사 설치
├─ data/
│  ├─ site.json             # 사이트 주소·브랜드명·작성자·제휴 이메일·네이버 확인 토큰·giscus·법적 정보·애드센스 설정
│  ├─ affiliate.json        # 제휴(어필리에이트) 설정 — 기본 enabled:false, items:[]. 실제 승인 후 링크를 채운다
│  ├─ journals.json         # 저널 1~9호(본문 블록·사진 경로·발행일)
│  ├─ places.json           # 국내 사우나·휴양림·온천·호텔 40곳 (미니앱 동기화 대상)
│  ├─ places_extra.json     # 2026-12-28 추가 발굴 국내 사우나 40곳 (build.py가 places.json과 병합 — 동기화해도 유지)
│  ├─ springs.json          # 국내 온천지구 12곳
│  ├─ overseas.json         # 해외 5개국 61곳
│  ├─ map.json              # 한국 SVG 경계·투영 상수 + 해외 지도 5개국
│  └─ scent_elements.json   # LÖYLY SCENT TABLE v1.0 — 향기 원소 20종(기계 판독·GEO용)
├─ assets/
│  ├─ css/site.css          # 전체 스타일 (반응형 1440 / 390)
│  ├─ js/map.js             # 지도 인터랙션 (탭·핀·상세카드·목록·예약 필터)
│  ├─ js/comments.js        # 댓글 1차 자동 검열 + giscus/브라우저 미리보기
│  ├─ js/map-data.js        # build.py가 data/*.json에서 생성(booking_url·booking_type 정규화 포함)
│  ├─ fonts/                # loyly-serif-sub.woff(빌드 생성) · anton · barlow-condensed · ibm-plex-mono
│  ├─ brand/favicon.png
│  └─ images/{journal,places,overseas,og}/
├─ index.html               # 홈 (히어로 · 사우나 바둑판 그리드 · 저널 아카이브 · 가이드 · 지도 · 매니페스토 · 향기 원소표)
├─ journal/<id>/index.html  # 저널 개별 URL (하단 댓글 포함)
├─ map/index.html           # 사우나 지도 (+ 크롤러용 정적 전체 목록 153곳, 예약·정보 링크)
├─ about/index.html         # 소개 · 편집 원칙 · 입점·홍보 문의 (#partnership)
├─ privacy/index.html       # 개인정보처리방침 (build.py build_privacy)
├─ terms/index.html         # 이용약관 (build.py build_terms)
├─ guide/private-sauna/index.html  # 사우나 추천 · 개인 사우나 · 프라이빗 사우나 가이드 (하단 댓글)
├─ guide/scent-blending/index.html # 향 조합 · 향수 만들기 가이드 + 인터랙티브 향 블렌더 (하단 댓글)
├─ sitemap.xml · rss.xml · robots.txt · 404.html · .nojekyll
```

## 댓글 · 자동 검열

- 모든 저널(`/journal/*/`)과 가이드(`/guide/*/`) 하단에 댓글 섹션이 들어갑니다.
- 1차 필터: `assets/js/comments.js` 의 `checkCommentModeration` — 성적 표현·음란/퇴폐·불법 의약품·카톡/텔레그램 유도·URL·전화번호·대출/도박/코인 광고·도배를 즉시 차단하고 안내합니다.
- 2차(서버) 필터: `.github/workflows/moderate-comments.yml` 이 `discussion_comment`(created·edited) 이벤트마다 `tools/moderate_comments.py` 를 실행해 같은 규칙으로 검사하고, 위반 댓글은 GitHub GraphQL `deleteDiscussionComment` 로 자동 삭제합니다(작성자 OWNER/MEMBER/COLLABORATOR·봇은 제외).
  - 워크플로 파일은 GitHub App 연결에 `workflows` 권한이 없어 직접 푸시할 수 없으므로, 저장소에 `tools/github-workflows/moderate-comments.yml` 템플릿으로 두었습니다. GitHub 웹에서 `.github/workflows/moderate-comments.yml` 로 복사하거나 연결에 workflows 권한을 준 뒤 복사하면 활성화됩니다.
- 현재 저장소는 **GitHub Discussions 가 꺼져 있어 giscus 연동 전**이며, 댓글 섹션은 브라우저에만 저장되는 **미리보기 댓글 + 자동 검열**로 먼저 동작합니다. 연결하려면 (저장소 관리자 1회):
  1. GitHub 저장소 `sunbear5020/loyly-club` → Settings → Features → **Discussions** 켜기
  2. https://github.com/apps/giscus 에서 giscus 앱을 이 저장소에 설치
  3. Discussions 에 `Comments` 카테고리 만들기 → `python3 projects/loyly-club-web/tools/setup_giscus.py --category Comments --write` → `python3 projects/loyly-club-web/build.py` → 커밋·푸시
- 단위 테스트: `cd projects/loyly-club-web && python3 -m unittest discover -s tools -p "test_*.py" -v`

## 예약 연결 (네이버 예약 · 공식 예약 페이지)

자체 예약 시스템은 두지 않고, 지도 카드·목록·홈 바둑판 타일에서 각 시설의 **네이버 예약** 또는 **공식 예약 페이지**로 바로 연결합니다.
- `booking_type: naver` 또는 `booking.naver.com`·`naver.me`·`place.naver.com/.../ticket`(네이버 플레이스 예약 탭) 링크 → **네이버 예약 →**
- `direct` / `partner` → **예약 바로가기 →** / **제휴 예약 →**
- `official` → **공식 사이트 →**
- 링크 없이 `bookable` 만 있으면 예약제로 표시(‘예약 가능만 보기’ 필터에 포함).

### 데이터의 예약 필드

`places.json` · `springs.json` · `overseas.json` 의 각 항목은 아래 필드를 지원합니다(`build.py` 가 `assets/js/map-data.js` 로 정규화):

| 필드 | 의미 |
|---|---|
| `booking_url` | 예약·안내 링크(최우선). 없으면 `bookUrl` → `url` → `link` → `website` → `official` 순으로 매핑 |
| `booking_type` | `naver`(네이버 예약), `direct`(예약 바로가기), `partner`(제휴 예약), `official`(공식 사이트), `none` |
| `bookable` | 예약제 운영 여부(링크가 없어도 ‘예약 가능만 보기’ 필터에 포함) |
| `featured` / `sponsored` | `추천` / `스폰서` 배지 표시용(실제 광고 데이터는 넣기 전까지 비워 둠) |

기본 매핑: `booking_url`·`bookUrl`·`url`·`link`·`website` → `direct`(‘예약 바로가기 →’), `official` 만 있으면 `official`(‘공식 사이트 →’).
지도 카드·목록의 **네이버 예약 →** / **예약 바로가기 →** / **공식 사이트 →** 버튼과 **예약 가능만 보기** 필터가 이 필드를 사용합니다.
홈 바둑판 타일 우상단 배지는 예약 링크가 있으면 외부 링크(새 탭)로 바로 연결합니다 — 네이버 예약은 `네이버 예약 ↗`, `official`은 `홈페이지 ↗`, 그 밖의 예약 링크는 `예약 ↗`, 링크 없이 `bookable`만 있으면 `예약`(텍스트).
`data/places.json`의 `booking_url`·`booking_type`은 `tools/sync_from_miniapp.py` 동기화 때 기존 값을 id 별로 이어 받아 유지됩니다.

## 새 저널 발행 절차 (매일 오전 9시 · 오후 5시, 하루 2편)

1. `scheduled-actions/🧖-뢰일리-클럽-저널-주간-연재`가 `mini-apps/saunaroad/index.html`의
   `var JOURNAL = [...]` 배열 끝에 새 에세이를 추가한다(기존 절차 그대로).
2. 웹 저널 동기화 + 빌드:

   ```bash
   cd /workspace
   python3 projects/loyly-club-web/tools/sync_from_miniapp.py --journals
   python3 projects/loyly-club-web/build.py
   ```

   - `sync_from_miniapp.py --journals`가 새 저널의 data URI 사진을 `assets/images/journal/<id>/`로 풀고
     `data/journals.json`을 갱신한다. `datePublished`는 새 호에 한해 오늘(Asia/Seoul) 날짜로 자동 기록된다
     (기존 호의 발행일은 유지).
   - `build.py`가 `journal/<id>/index.html`, 홈의 피처드·아카이브, `sitemap.xml`, `rss.xml`, OG 이미지,
     서체 서브셋, `assets/js/map-data.js`를 다시 만든다.

3. 배포(저장소가 원격에 연결돼 있을 때):

   ```bash
   cd /workspace/projects/loyly-club-web
   git add -A && git commit -m "저널 N호(<id>) 추가 — 웹 저널 반영" && git push origin main && git push origin main:gh-pages
   ```

   GitHub Pages가 `gh-pages` 브랜치 `/` 루트를 서빙하므로 푸시 후 1~2분 안에 반영된다.

> 미니앱 데이터 전체(지도 153곳·해외 지도·사진)까지 다시 맞추려면 `--journals` 없이
> `python3 projects/loyly-club-web/tools/sync_from_miniapp.py` 를 실행한다.
> (이때 `assets/images/*`의 기존 파일은 덮어쓰지 않으며, 새 이미지·변경된 이미지만 채워진다.)
> 전체 동기화는 미니앱 원본인 `places.json`(40곳)만 다시 쓰고, `places_extra.json`(40곳)은 건드리지 않는다.
> `build.py`가 둘을 합쳐 읽으므로 동기화 뒤에도 국내 92곳·전체 153곳이 유지된다.
> 폐업으로 확인된 시설(예: 위크엔더스 바쓰 `weekenders`, 2025-12-25 폐업)은 `tools/sync_from_miniapp.py` 의 `EXCLUDED_PLACE_IDS` 에 적어 미니앱 원본에 남아 있어도 동기화 때 다시 들어오지 않는다.

## LÖYLY SCENT TABLE (사우나 · 숲 향기 원소표)

- 원소 데이터는 `data/scent_elements.json` 하나만 고치고 `build.py`를 다시 실행하면 홈(`#scent-table`)의 타일·상세 패널·전체 원소 사전·`DefinedTermSet` JSON-LD·`data/scent_elements.json` 공개 파일에 함께 반영된다.
- 각 원소: `id` · `symbol`(2글자) · `stage`(top/heart/base/earth) · `mark`(○/△/□/◇) · `name_ko` · `name_en` · `compound` · `source_ko` · `compounds[]` · `character_ko` · `context_ko`.
- 격자 배치는 같은 파일의 `layout.positions`(열·행, 8열 기준)를 따른다. 1040px 이하에서는 자동 흐름으로 바뀐다.
- 문구 원칙: 후각·화학 설명만 적고 치료·예방 등 의학적 효능을 단정하지 않는다(`note` 참고).

## 법적 페이지 · 광고·제휴 슬롯

### 법적 페이지 (`/privacy/` · `/terms/`)

- `build.py`의 `privacy_page_html()`·`terms_page_html()`이 `privacy/index.html`·`terms/index.html`을 만들고, `sitemap.xml`에도 자동으로 넣습니다(현재 16 URL).
- 시행일·운영자·개인정보 보호책임자·보유 기간은 `data/site.json`의 `legal` 객체에서 고칩니다(`effective_date`, `operator`, `privacy_officer`, `retention_inquiry_months`, `retention_auto_months`).
- 모든 페이지 공통 푸터(`foot-legal`)와 `/about/` 05 Contact에 두 페이지 링크가 들어갑니다.
- 내용을 바꿀 때는 실제 상태(댓글 localStorage 미리보기 / giscus 연동 여부, AdSense·애널리틱스 도입 여부)와 맞춰 시행일을 함께 고칩니다.

### 광고(Google AdSense) 슬롯

- `data/site.json`의 `adsense_client`와 `adsense_slots`가 **모두 비어 있는 지금은 광고 스크립트·슬롯·빈 박스가 어디에도 출력되지 않습니다**(`ad_slot()`이 빈 문자열 반환).
- 승인 후 할 일: ① `adsense_client`에 `ca-pub-…`(또는 `pub-…`) 입력 ② AdSense 대시보드에서 만든 광고 단위 ID를 `adsense_slots`의 슬롯 이름에 입력(`default`에 넣으면 나머지 슬롯이 공통으로 사용) ③ `python3 build.py` → 커밋·푸시.
- 슬롯 이름과 위치: `journal-in`(저널 본문 두 번째 사진 뒤) · `journal-end`(저널 본문 끝, 정정 안내 앞) · `home`(홈 저널 아카이브 아래) · `map`(지도 도구 아래·전체 목록 위) · `guide`(가이드 2종 본문 중간·FAQ 앞). `about`·`privacy`·`terms`·`404`에는 광고를 넣지 않습니다.
- `adsense_client`가 채워지면 모든 페이지 `<head>`에 `google-adsense-account` 메타와 `adsbygoogle.js` 스크립트가 자동으로 들어갑니다.
- **`ads.txt`**: 승인 전에는 루트에 `ads.txt`를 만들지 않습니다. 승인 후 `tools/ads.txt.template` 안내대로 발급받은 `pub-…` 한 줄을 루트 `ads.txt`로 복사해 커밋·푸시하면 `https://theloyly.kr/ads.txt`가 됩니다(`build.py`는 건드리지 않음).

### 제휴(어필리에이트) 슬롯 — `data/affiliate.json`

- 기본값은 `enabled: false`, `items: []`, `placements: {}`이며, 이 상태에서는 제휴 고지 바(`disclosure-bar`)·상품 카드(`affiliate-box`)·링크가 **하나도 렌더되지 않습니다**.
- 실제 승인(쿠팡 파트너스·아고다 등) 후 `items`에 링크를, `placements`에 노출할 페이지 키와 상품 id를 넣고 `enabled`를 `true`로 바꾼 뒤 빌드합니다. 링크는 각 프로그램 대시보드의 링크 생성기에서 발급받은 URL만 넣습니다.
- 페이지 키: `journal:<저널 id>`(예: `journal:rajaportti`), `guide:private-sauna`, `guide:scent-blending`. 제목은 `titles`에서 키별로 바꿀 수 있습니다(기본 `SAUNA KIT · 이 공간을 집에서`).
- 렌더되는 링크 속성은 항상 `rel="sponsored nofollow noopener" target="_blank"`이며, 고지 바는 제휴 상품이 실제로 연결된 글에만 본문 첫 부분에 나옵니다.

```json
{
  "enabled": true,
  "items": [
    {
      "id": "hinoki-oil",
      "label": "편백 아로마 오일",
      "note": "사우나 로일리 물 1L에 한두 방울",
      "url": "<쿠팡 파트너스 대시보드에서 발급한 링크>",
      "partner": "coupang",
      "category": "oil"
    }
  ],
  "placements": { "guide:scent-blending": ["hinoki-oil"] }
}
```

- `programs`의 `disclosure`(예: 쿠팡 파트너스 지정 고지문)는 상품 카드 아래 안내에, `disclosure`는 글 첫 부분 제휴 고지 바에 쓰입니다. `cta`는 링크 오른쪽 문구(예: `쿠팡에서 보기 ↗`)입니다.

## 자주 고치는 곳

- **브랜드명·사이트 이름**: `data/site.json` → `site_name` · `name_ko` · `name_en` · `alias_ko` (JSON-LD `alternateName` 은 `build.py` 의 `BRAND_ALT`).
- **제휴·광고 문의 이메일**: `data/site.json` → `partnership_email` (예: 전용 이메일로 교체 후 `build.py`).
  소개 페이지 `#partnership`과 모든 페이지 푸터에 자동 반영된다.
- **네이버 서치어드바이저 소유확인**: `data/site.json` → `naver_verification` 토큰. `build.py` 의 `<head>` 가 모든 페이지에
  `<meta name="naver-site-verification" content="...">` 를 출력한다(2026-12-28 `https://theloyly.kr/` 새 사이트 등록 시 발급된 토큰 `0cd1173dd0b9ddd111993f5ae5a67b380337f2bb`).
- **사이트 주소**: `data/site.json` → `base_url`.
- **giscus 설정**: `data/site.json` → `giscus` (`enabled`·`repo`·`repo_id`·`category`·`category_id`·`mapping`).

## 네이버 서치어드바이저 등록 (사용자/메인에서 1회)

1. https://searchadvisor.naver.com → 사이트 추가 → `https://theloyly.kr/`
2. 소유확인: 'HTML 태그' 방식 — 위 토큰이 이미 모든 페이지 `<meta name="naver-site-verification">` 로 들어 있습니다.
3. 서치어드바이저 → **요청 → 사이트맵 제출**: `sitemap.xml`
4. **요청 → RSS 제출**: `rss.xml`
5. 수집 요청으로 홈·주요 저널 URL을 요청하고, '웹페이지 수집'에서 Yeti 차단이 없는지 확인.

`robots.txt`는 `User-agent: *`와 `User-agent: Yeti` 모두 `Allow: /`이며 `Sitemap:`·`RSS:` 경로를 명시한다.

## 검증

```bash
cd /workspace
LD_LIBRARY_PATH=/workspace/.libs/usr/lib/x86_64-linux-gnu:/workspace/.cache/chromelibs/usr/lib/x86_64-linux-gnu \
  python3 projects/loyly-club-web/tools/verify_site.py > work-loyly-web/verify_report.json
```

홈·저널·지도(한국/일본/아이슬란드)·소개를 데스크톱(1440×900)·모바일(390×844)·JS 꺼짐 상태로 검사하고,
콘솔 에러·페이지 에러·깨진 이미지·4xx·가로 넘침을 점검합니다.
스크린샷: `deliverables/loyly_web_home_desktop.png`, `loyly_web_home_mobile.png`,
`loyly_web_journal8_mobile.png`, `loyly_web_map_desktop.png`.
