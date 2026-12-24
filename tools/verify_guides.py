# -*- coding: utf-8 -*-
"""SEO 가이드 2종 + 메타 보강 + 향 블렌더 — 로컬 HTTP 서버 + Playwright 검증.

    LD_LIBRARY_PATH=/workspace/.libs/usr/lib/x86_64-linux-gnu python3 projects/loyly-club-web/tools/verify_guides.py
"""
import functools
import http.server
import json
import socketserver
import threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path('/workspace/projects/loyly-club-web')
DELIV = Path('/workspace/deliverables')
SHOT = Path('/workspace/work-loyly-web/shots_guides')
SHOT.mkdir(parents=True, exist_ok=True)
DELIV.mkdir(parents=True, exist_ok=True)

PORT = 8767


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


Handler = functools.partial(Quiet, directory=str(ROOT))
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.ThreadingTCPServer(('127.0.0.1', PORT), Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{PORT}'

report = {'pages': [], 'console': [], 'pageerrors': [], 'broken': [], 'http4xx': [], 'header': {}, 'blender': {}, 'nojs': {}}


def attach(page, label):
    page.on('console', lambda m: report['console'].append({'page': label, 'type': m.type, 'text': m.text}) if m.type == 'error' else None)
    page.on('pageerror', lambda e: report['pageerrors'].append({'page': label, 'error': str(e)}))
    page.on('response', lambda r: report['http4xx'].append({'page': label, 'url': r.url, 'status': r.status}) if r.status >= 400 else None)


FORCE_IMGS = """async () => {
  const ims = Array.from(document.images);
  ims.forEach(i => { i.loading = 'eager'; });
  await Promise.all(ims.map(i => (i.complete && i.naturalWidth > 0) ? Promise.resolve() : new Promise(r => {
    i.addEventListener('load', r, {once:true}); i.addEventListener('error', r, {once:true}); setTimeout(r, 5000);
  })));
}"""


def load_images(page, wait_ms=700):
    try:
        page.evaluate(FORCE_IMGS)
    except Exception as e:
        report['console'].append({'page': 'load_images', 'type': 'error', 'text': str(e)})
    page.wait_for_timeout(wait_ms)


def check_images(page, label='page'):
    load_images(page)
    bad = page.evaluate("""() => Array.from(document.images).filter(i => !i.complete || i.naturalWidth === 0).map(i => i.currentSrc || i.src)""")
    for b in bad:
        report['broken'].append({'page': label, 'src': b})
    return bad


def check_overflow(page):
    return page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")


def warm(page, steps=700):
    h = page.evaluate("document.body.scrollHeight")
    y = 0
    while y < h:
        page.evaluate(f"window.scrollTo(0,{y})")
        page.wait_for_timeout(70)
        y += steps
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(350)
    page.evaluate("window.scrollTo(0,0)")
    page.wait_for_timeout(300)


def fullshot(page, path):
    page.evaluate("() => { const h = document.querySelector('.site-head'); if (h) { h.dataset.prevPos = h.style.position; h.style.position = 'static'; } window.scrollTo(0, 0); }")
    page.wait_for_timeout(150)
    page.screenshot(path=str(path), full_page=True)
    page.evaluate("() => { const h = document.querySelector('.site-head'); if (h) { h.style.position = h.dataset.prevPos || ''; } }")
    page.wait_for_timeout(100)


def header_metrics(page):
    return page.evaluate("""() => {
      const rect = e => { const r = e.getBoundingClientRect(); return {l: r.left, r: r.right, t: r.top, b: r.bottom, w: r.width, h: r.height}; };
      const brand = document.querySelector('.site-head .brand');
      const nav = document.querySelector('.site-nav');
      const items = Array.from(document.querySelectorAll('.site-nav a')).map(a => { const r = a.getBoundingClientRect(); return {t: a.querySelector('.en').textContent, l: r.left, r: r.right, top: r.top, bot: r.bottom}; });
      const sound = document.querySelector('.sound-toggle');
      const head = document.querySelector('.site-head');
      const br = rect(brand), nr = rect(nav), sr = rect(sound), hr = rect(head);
      let overlaps = 0;
      for (let i = 0; i < items.length; i++) {
        for (let j = i + 1; j < items.length; j++) {
          if (items[i].r > items[j].l + 0.5 && items[i].l < items[j].r - 0.5) overlaps++;
        }
      }
      return {
        items: items.length, labels: items.map(x => x.t),
        brandRight: br.r, navLeft: nr.l, navRight: nr.r, soundLeft: sr.l, soundRight: sr.r,
        brandVsNav: +(br.r - nr.l).toFixed(1), navVsSound: +(nr.r - sr.l).toFixed(1), soundBeyondHead: +(sr.r - hr.r).toFixed(1),
        itemOverlaps: overlaps,
        navTop: +nr.t.toFixed(1), navBottom: +nr.b.toFixed(1), headH: +hr.h.toFixed(1),
        allInView: items.every(x => x.l >= 0 && x.r <= window.innerWidth),
      };
    }""")


def goto(page, path):
    page.goto(BASE + path, wait_until='load')
    page.wait_for_timeout(450)
    page.evaluate("window.scrollTo(0,0)")


with sync_playwright() as p:
    browser = p.chromium.launch()

    # ---------- Desktop 1920 x 1080 / 1440 x 900
    for w, h in [(1920, 1080), (1440, 900)]:
        ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1)
        page = ctx.new_page()
        attach(page, f'desktop{w}')

        for path, label in [('/', 'home'), ('/guide/private-sauna/', 'guide-sauna'), ('/guide/scent-blending/', 'guide-scent'), ('/map/', 'map')]:
            goto(page, path)
            if label in ('home', 'map'):
                page.wait_for_timeout(500)
            if label == 'guide-scent':
                # 기본 상태(북유럽 자작나무 숲 3종 선택)
                page.wait_for_timeout(300)
            pg = {
                'page': f'{label} {w}x{h}',
                'title': page.title(),
                'h1': page.locator('h1').inner_text().replace('\n', ' / '),
                'overflow': check_overflow(page),
                'broken': check_images(page),
                'scrollHeight': page.evaluate("document.body.scrollHeight"),
                'header': header_metrics(page),
            }
            report['pages'].append(pg)
            report['header'][f'{label}-{w}'] = pg['header']
            if w == 1920 and label == 'guide-sauna':
                warm(page)
                load_images(page)
                fullshot(page, DELIV / 'loyly_guide_sauna_1920.png')
            if w == 1920 and label == 'guide-scent':
                warm(page)
                load_images(page)
                fullshot(page, DELIV / 'loyly_guide_scent_1920.png')
            if w == 1440 and label == 'guide-scent':
                page.locator('#blender').scroll_into_view_if_needed()
                page.wait_for_timeout(300)
                page.screenshot(path=str(SHOT / 'scent_blender_desktop1440.png'))
            if w == 1440 and label == 'home':
                page.locator('#guides').scroll_into_view_if_needed()
                page.wait_for_timeout(300)
                page.screenshot(path=str(SHOT / 'home_guides_desktop1440.png'))
            if w == 1440 and label == 'guide-sauna':
                page.locator('#gd-cand').scroll_into_view_if_needed()
                page.wait_for_timeout(300)
                page.screenshot(path=str(SHOT / 'sauna_candidates_desktop1440.png'))

        # ---------- blender interaction (1440)
        if w == 1440:
            goto(page, '/guide/scent-blending/')
            b = {}
            b['initial'] = {
                'count': page.locator('#sbCount').inner_text(),
                'selected': page.locator('#sbGrid .el.is-on').count(),
                'dir': page.locator('#sbDir').inner_text(),
                'bars': page.locator('#sbBars .pct').all_inner_texts(),
                'chips': page.locator('#sbPicked .sb-chip').count(),
                'sauna': page.locator('#sbUseSauna').inner_text(),
            }
            page.locator('#sbGrid .el[data-el="hi"]').click()
            page.wait_for_timeout(200)
            b['add4'] = {
                'count': page.locator('#sbCount').inner_text(),
                'selected': page.locator('#sbGrid .el.is-on').count(),
                'bars': page.locator('#sbBars .pct').all_inner_texts(),
                'dir': page.locator('#sbDir').inner_text(),
                'pressed': page.locator('#sbGrid .el[data-el="hi"]').get_attribute('aria-pressed'),
            }
            # 5th → rejected
            page.locator('#sbGrid .el[data-el="ge"]').click()
            page.wait_for_timeout(200)
            b['max4_reject'] = {
                'count': page.locator('#sbCount').inner_text(),
                'selected': page.locator('#sbGrid .el.is-on').count(),
                'msg': page.locator('#sbMsg').inner_text(),
                'ge_pressed': page.locator('#sbGrid .el[data-el="ge"]').get_attribute('aria-pressed'),
            }
            # remove one via chip ×
            page.locator('#sbPicked [data-remove="hi"]').click()
            page.wait_for_timeout(200)
            b['remove_chip'] = {
                'count': page.locator('#sbCount').inner_text(),
                'selected': page.locator('#sbGrid .el.is-on').count(),
                'hi_pressed': page.locator('#sbGrid .el[data-el="hi"]').get_attribute('aria-pressed'),
            }
            # reset → empty
            page.locator('#sbReset').click()
            page.wait_for_timeout(200)
            b['reset'] = {
                'count': page.locator('#sbCount').inner_text(),
                'selected': page.locator('#sbGrid .el.is-on').count(),
                'dir': page.locator('#sbDir').inner_text(),
                'empty_text': page.locator('#sbPicked').inner_text(),
            }
            # pick 2 citrus/mint tops → direction
            page.locator('#sbGrid .el[data-el="li"]').click()
            page.wait_for_timeout(150)
            b['one'] = {'msg': page.locator('#sbMsg').inner_text(), 'count': page.locator('#sbCount').inner_text()}
            page.locator('#sbGrid .el[data-el="eu"]').click()
            page.wait_for_timeout(200)
            b['two'] = {
                'count': page.locator('#sbCount').inner_text(),
                'dir': page.locator('#sbDir').inner_text(),
                'bars': page.locator('#sbBars .pct').all_inner_texts(),
                'sauna': page.locator('#sbUseSauna').inner_text(),
                'diffuser': page.locator('#sbUseDiffuser').inner_text(),
                'perfume': page.locator('#sbUsePerfume').inner_text(),
                'notes': page.locator('#sbNotes li').count(),
                'msg': page.locator('#sbMsg').inner_text(),
            }
            # screenshot with selection
            page.locator('#blender').scroll_into_view_if_needed()
            page.wait_for_timeout(350)
            page.screenshot(path=str(SHOT / 'scent_blender_clicked_1440.png'))
            report['blender'] = b

        ctx.close()

    # ---------- Mobile 390 x 844
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    page = ctx.new_page()
    attach(page, 'mobile')
    for path, label in [('/', 'home'), ('/guide/private-sauna/', 'guide-sauna'), ('/guide/scent-blending/', 'guide-scent'), ('/map/', 'map')]:
        goto(page, path)
        page.wait_for_timeout(300)
        pg = {
            'page': f'{label} mobile 390x844',
            'title': page.title(),
            'h1': page.locator('h1').inner_text().replace('\n', ' / '),
            'overflow': check_overflow(page),
            'broken': check_images(page),
            'scrollHeight': page.evaluate("document.body.scrollHeight"),
            'header': header_metrics(page),
        }
        report['pages'].append(pg)
        report['header'][f'{label}-390'] = pg['header']
        if label == 'guide-scent':
            warm(page, 600)
            load_images(page)
            fullshot(page, DELIV / 'loyly_guide_scent_mobile.png')
            page.screenshot(path=str(SHOT / 'scent_mobile_fold.png'))
            # mobile blender click
            el = page.locator('#blender')
            el.scroll_into_view_if_needed()
            page.wait_for_timeout(300)
            page.screenshot(path=str(SHOT / 'scent_blender_mobile.png'))
            page.locator('#sbGrid .el[data-el="su"]').click()
            page.wait_for_timeout(250)
            report['blender']['mobile'] = {
                'count': page.locator('#sbCount').inner_text(),
                'dir': page.locator('#sbDir').inner_text(),
                'overflow': check_overflow(page),
            }
        if label == 'guide-sauna':
            page.locator('#gd-check').scroll_into_view_if_needed()
            page.wait_for_timeout(300)
            page.screenshot(path=str(SHOT / 'sauna_mobile_checklist.png'))
            page.locator('#gd-cand').scroll_into_view_if_needed()
            page.wait_for_timeout(300)
            page.screenshot(path=str(SHOT / 'sauna_mobile_candidates.png'))
    ctx.close()

    # ---------- No-JS check
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900}, java_script_enabled=False)
    page = ctx.new_page()
    attach(page, 'nojs')
    page.goto(BASE + '/guide/private-sauna/', wait_until='load')
    nojs = {
        'sauna_crit': page.locator('.crit').count(),
        'sauna_gck': page.locator('.gck li').count(),
        'sauna_cand': page.locator('.cand').count(),
        'sauna_faq': page.locator('.faq-q').count(),
        'sauna_has_sisu': '시수하우스' in page.content(),
        'sauna_has_mul': '물의집' in page.content(),
        'sauna_body_len': len(page.locator('.gd-body').inner_text()),
    }
    page.goto(BASE + '/guide/scent-blending/', wait_until='load')
    nojs.update({
        'scent_tiles': page.locator('#sbGrid .el').count(),
        'scent_recipes': page.locator('.rec').count(),
        'scent_has_recipe_birch': '북유럽 자작나무 숲' in page.content(),
        'scent_has_recipe_smoky': '스모키 저녁 휴식' in page.content(),
        'scent_has_perfume': '오 드 뚜왈렛' in page.content(),
        'scent_elems': page.locator('.elrows li').count(),
        'scent_faq': page.locator('.faq-q').count(),
        'scent_static_panel_dir': page.locator('#sbDir').inner_text(),
        'scent_body_len': len(page.locator('.gd-body').inner_text()),
    })
    page.goto(BASE + '/', wait_until='load')
    nojs.update({
        'home_gb_cards': page.locator('.gb-card').count(),
        'home_guide_links': page.locator('a[href^="guide/"]').count(),
        'home_nav_guide': page.locator('.site-nav a[href="#guides"]').count(),
    })
    report['nojs'] = nojs
    ctx.close()

    browser.close()

srv.shutdown()

# ---------- built HTML keyword checks
checks = {}
for pth, must in [
    ('index.html', ['뢰일리클럽', '뢰일리 클럽', '사우나 추천', '프라이빗 사우나', '개인 사우나', '향 조합', '향수 만들기', 'guide/private-sauna/', 'guide/scent-blending/']),
    ('guide/private-sauna/index.html', ['사우나 추천', '개인 사우나', '프라이빗 사우나', '뢰일리클럽', 'FAQPage', 'ItemList', 'map/#place-sisu', 'guide/scent-blending/']),
    ('guide/scent-blending/index.html', ['향', '향 조합', '향수 만들기', 'HowTo', 'FAQPage', 'scent_elements', '북유럽 자작나무 숲', '오 드 퍼퓸', '의학적 효능', 'guide/private-sauna/']),
    ('map/index.html', ['사우나 추천', '개인 사우나', '프라이빗 사우나', 'guide/private-sauna/']),
]:
    t = (ROOT / pth).read_text(encoding='utf-8')
    checks[pth] = {k: (k in t) for k in must}
report['keyword_checks'] = checks

print(json.dumps(report, ensure_ascii=False, indent=1))
Path('/workspace/work-loyly-web/verify_guides_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
