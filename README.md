# 뢰일리 클럽 (LÖYLY CLUB) — 사우나 × 향기 연구 웹 저널

`https://sunbear5020.github.io/loyly-club/` — GitHub Pages로 배포하는 정적 사이트입니다.
예약·챗봇 없이 **사우나 저널 + 전국·해외 사우나 지도 114곳 + LÖYLY SCENT TABLE(향기 원소표 20종) + 소개**를 담은 매거진형 웹 저널입니다.
2026-12 리디자인은 Oo La Lab(`oola-lab.com/pages/chemistry-of-oo`) 스타일을 따릅니다 — 화이트 바 · 다크 `#0F0F0E` 히어로/매니페스토 · 직교 그리드와 레지스트레이션 크로스 · Anton(초고굵기) + Barlow Condensed Italic(얇은 이탤릭) · 인터랙티브 향기 원소표.

## 구조

```
projects/loyly-club-web/
├─ build.py                 # 정적 HTML·sitemap·rss·robots·OG·서브셋 서체 생성기
├─ tools/
│  ├─ sync_from_miniapp.py  # 미니앱(index.html) → data/*.json + assets/images 동기화
│  ├─ optimize_images.py    # 120KB 초과 JPEG 용량 다듬기(선택)
│  ├─ verify_oola.py        # Playwright 검증(데스크톱 1440×900 · 모바일 390×844 · 향기 원소 클릭)
│  └─ verify_guides.py      # SEO 가이드 2종·향 블렌더·헤더 검증(1920/1440/390 · JS 꺼짐 · 스크린샷)
├─ data/
│  ├─ site.json             # 사이트 주소·작성자·제휴 이메일(한 곳에서 수정)
│  ├─ journals.json         # 저널 1~8호(본문 블록·사진 경로·발행일)
│  ├─ places.json           # 국내 사우나·휴양림·온천·호텔 41곳
│  ├─ springs.json          # 국내 온천지구 12곳
│  ├─ overseas.json         # 해외 5개국 61곳
│  ├─ map.json              # 한국 SVG 경계·투영 상수 + 해외 지도 5개국
│  └─ scent_elements.json   # LÖYLY SCENT TABLE v1.0 — 향기 원소 20종(기계 판독·GEO용)
├─ assets/
│  ├─ css/site.css          # 전체 스타일 (반응형 1440 / 390)
│  ├─ js/map.js             # 지도 인터랙션 (탭·핀·상세카드·목록)
│  ├─ js/map-data.js        # build.py가 data/*.json에서 생성
│  ├─ fonts/                # loyly-serif-sub.woff(빌드 생성) · anton · barlow-condensed · ibm-plex-mono
│  ├─ brand/favicon.png
│  └─ images/{journal,places,overseas,og}/
├─ index.html               # 홈 (히어로 · 매니페스토 · 향기 원소표 · 저널 아카이브)
├─ journal/<id>/index.html  # 저널 1~8호 개별 URL
├─ map/index.html           # 사우나 지도 (+ Yeti용 정적 전체 목록 114곳)
├─ about/index.html         # 소개 · 제휴·스폰서 저널·광고 문의 (#partnership)
├─ guide/private-sauna/index.html  # 사우나 추천 · 개인 사우나 · 프라이빗 사우나 가이드 (FAQPage · ItemList)
├─ guide/scent-blending/index.html # 향 조합 · 향수 만들기 가이드 + 인터랙티브 향 블렌더 (HowTo · FAQPage)
├─ sitemap.xml · rss.xml · robots.txt · 404.html · .nojekyll
```

## 새 저널 발행 절차 (매주 화·금 09:30)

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
   git add -A && git commit -m "저널 N호(<id>) 추가 — 웹 저널 반영" && git push origin main
   ```

   GitHub Pages가 `main` 브랜치 `/` 루트를 서빙하므로 푸시 후 1~2분 안에 반영된다.

> 미니앱 데이터 전체(지도 114곳·해외 지도·사진)까지 다시 맞추려면 `--journals` 없이
> `python3 projects/loyly-club-web/tools/sync_from_miniapp.py` 를 실행한다.
> (이때 `assets/images/*`의 기존 파일은 덮어쓰지 않으며, 새 이미지·변경된 이미지만 채워진다.)

## LÖYLY SCENT TABLE (사우나 · 숲 향기 원소표)

- 원소 데이터는 `data/scent_elements.json` 하나만 고치고 `build.py`를 다시 실행하면 홈(`#scent-table`)의 타일·상세 패널·전체 원소 사전·`DefinedTermSet` JSON-LD·`data/scent_elements.json` 공개 파일에 함께 반영된다.
- 각 원소: `id` · `symbol`(2글자) · `stage`(top/heart/base/earth) · `mark`(○/△/□/◇) · `name_ko` · `name_en` · `compound` · `source_ko` · `compounds[]` · `character_ko` · `context_ko`.
- 격자 배치는 같은 파일의 `layout.positions`(열·행, 8열 기준)를 따른다. 1040px 이하에서는 자동 흐름으로 바뀐다.
- 문구 원칙: 후각·화학 설명만 적고 치료·예방 등 의학적 효능을 단정하지 않는다(`note` 참고).

## 자주 고치는 곳

- **제휴·광고 문의 이메일**: `data/site.json` → `partnership_email` (예: 전용 이메일로 교체 후 `build.py`).
  소개 페이지 `#partnership`과 모든 페이지 푸터에 자동 반영된다.
- **네이버 서치어드바이저 소유확인**: `index.html` `<head>`의
  `<!-- naver-site-verification: 여기에 서치어드바이저 토큰 추가 -->` 주석 자리에
  발급된 `<meta name="naver-site-verification" content="...">`를 넣는다(템플릿은 `build.py`의 `build_home`).
- **사이트 주소**: `data/site.json` → `base_url`.

## 네이버 서치어드바이저 등록 (사용자/메인에서 1회)

1. https://searchadvisor.naver.com → 사이트 추가 → `https://sunbear5020.github.io/loyly-club/`
2. 소유확인: 'HTML 태그' 방식 → 발급된 `<meta name="naver-site-verification" content="...">`를
   `projects/loyly-club-web/index.html` `<head>`의 주석 위치에 붙이고 커밋·푸시
   (또는 'HTML 파일 업로드' 방식으로 안내된 파일을 사이트 루트에 두고 푸시).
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

홈·저널 8호·7호·지도(한국/일본/아이슬란드)·소개를 데스크톱(1440×900)·모바일(390×844)·JS 꺼짐 상태로 검사하고,
콘솔 에러·페이지 에러·깨진 이미지·4xx·가로 넘침을 점검한다.
스크린샷: `deliverables/loyly_web_home_desktop.png`, `loyly_web_home_mobile.png`,
`loyly_web_journal8_mobile.png`, `loyly_web_map_desktop.png`.
