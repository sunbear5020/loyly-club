# -*- coding: utf-8 -*-
"""뢰일리 클럽 웹 저널 로컬 HTTP 서버 + Playwright 검증."""
import http.server, socketserver, threading, functools, json, sys, time, os
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path('/workspace/projects/loyly-club-web')
DELIV = Path('/workspace/deliverables')
SHOT = Path('/workspace/work-loyly-web/shots')
SHOT.mkdir(parents=True, exist_ok=True)

PORT = 8765

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

Handler = functools.partial(Quiet, directory=str(ROOT))
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.ThreadingTCPServer(('127.0.0.1', PORT), Handler)
t = threading.Thread(target=srv.serve_forever, daemon=True); t.start()
BASE = f'http://127.0.0.1:{PORT}'

report = {'pages': [], 'console': [], 'pageerrors': [], 'broken': [], 'http4xx': []}


def attach(page, label):
    page.on('console', lambda m: report['console'].append({'page': label, 'type': m.type, 'text': m.text}) if m.type in ('error', 'warning') else None)
    page.on('pageerror', lambda e: report['pageerrors'].append({'page': label, 'error': str(e)}))
    page.on('response', lambda r: report['http4xx'].append({'page': label, 'url': r.url, 'status': r.status}) if r.status >= 400 else None)


FORCE_IMGS = """async () => {
  const ims = Array.from(document.images);
  ims.forEach(i => { i.loading = 'eager'; });
  await Promise.all(ims.map(i => (i.complete && i.naturalWidth > 0) ? Promise.resolve() : new Promise(r => {
    i.addEventListener('load', r, {once:true}); i.addEventListener('error', r, {once:true}); setTimeout(r, 5000);
  })));
}"""


def load_images(page):
    try:
        page.evaluate(FORCE_IMGS)
    except Exception as e:
        report['console'].append({'page': 'load_images', 'type': 'error', 'text': str(e)})
    page.wait_for_timeout(900)


def check_images(page, label):
    load_images(page)
    bad = page.evaluate("""() => Array.from(document.images).filter(i => !i.complete || i.naturalWidth === 0).map(i => i.currentSrc || i.src)""")
    for b in bad:
        report['broken'].append({'page': label, 'src': b})
    return bad


def check_overflow(page, label):
    return page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")


def fullshot(page, path):
    """sticky 헤더가 전체 페이지 캡처에 겹쳐 찍히지 않도록 잠시 고정을 풀고 찍는다."""
    page.evaluate("() => { const h = document.querySelector('.site-head'); if (h) { h.dataset.prevPos = h.style.position; h.style.position = 'static'; } window.scrollTo(0, 0); }")
    page.wait_for_timeout(150)
    page.screenshot(path=str(path), full_page=True)
    page.evaluate("() => { const h = document.querySelector('.site-head'); if (h) { h.style.position = h.dataset.prevPos || ''; } }")
    page.wait_for_timeout(100)


def warm(page, steps=600):
    h = page.evaluate("document.body.scrollHeight")
    y = 0
    while y < h:
        page.evaluate(f"window.scrollTo(0,{y})")
        page.wait_for_timeout(110)
        y += steps
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(500)
    page.evaluate("window.scrollTo(0,0)")
    page.wait_for_timeout(400)


with sync_playwright() as p:
    browser = p.chromium.launch()
    # ---------- Desktop
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900}, device_scale_factor=1)
    page = ctx.new_page(); attach(page, 'desktop')
    page.goto(BASE + '/', wait_until='networkidle')
    page.evaluate("window.scrollTo(0,0)")
    check_images(page, 'home-d-pre')
    warm(page)
    fullshot(page, DELIV / 'loyly_web_home_desktop.png')
    page.evaluate("window.scrollTo(0,0)")
    page.screenshot(path=str(SHOT / 'home_desktop_fold.png'))
    report['pages'].append({'page': 'home desktop', 'title': page.title(), 'h1': page.locator('h1').inner_text(), 'overflow': check_overflow(page, 'home-d'), 'broken': check_images(page, 'home-d'), 'cards': page.locator('.jcard').count()})

    # journal 8 desktop
    page.goto(BASE + '/journal/sompasauna/', wait_until='networkidle')
    page.evaluate("window.scrollTo(0,0)")
    load_images(page)
    page.screenshot(path=str(SHOT / 'journal8_desktop.png'), full_page=False)
    page.evaluate("window.scrollTo(0, 1750)")
    page.wait_for_timeout(400)
    page.screenshot(path=str(SHOT / 'journal8_desktop_body.png'))
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(400)
    page.screenshot(path=str(SHOT / 'journal8_desktop_foot.png'))
    report['pages'].append({'page': 'journal8 desktop', 'title': page.title(), 'h1': page.locator('h1').inner_text(), 'overflow': check_overflow(page, 'j8-d'), 'broken': check_images(page, 'j8-d'), 'imgs': page.locator('.art img').count()})

    # map desktop
    page.goto(BASE + '/map/', wait_until='networkidle')
    page.evaluate("window.scrollTo(0,0)")
    page.wait_for_timeout(500)
    page.screenshot(path=str(SHOT / 'map_desktop_top.png'), full_page=False)
    # 지도 카드가 한 화면에 다 들어오도록 지도 도구 위치로 내려서 캡처
    page.evaluate("() => { const el = document.querySelector('.map-shell'); window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 86); }")
    page.wait_for_timeout(350)
    page.screenshot(path=str(DELIV / 'loyly_web_map_desktop.png'), full_page=False)
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(200)
    pins_kr = page.locator('#kpins .pin').count(); pins_seoul = page.locator('#kseoulpins .pin').count()
    report['pages'].append({'page': 'map kr desktop', 'title': page.title(), 'pins_main': pins_kr, 'pins_seoul': pins_seoul, 'overflow': check_overflow(page, 'map-d'), 'broken': check_images(page, 'map-d')})
    # click a pin
    target = page.locator('#kpins .pin:not(.is-on)').first
    tname = target.get_attribute('aria-label')
    target.locator('.dot').click(); page.wait_for_timeout(250)
    report['map_click'] = {'target': tname, 'card': page.locator('.spot-name').inner_text()}
    # filter chip
    page.locator('#kFilters .chip[data-kf="sauna"]').click(); page.wait_for_timeout(300)
    report['filter_sauna'] = {'list': page.locator('#spotList .spot-item').count(), 'pins_main': page.locator('#kpins .pin').count(), 'pins_seoul': page.locator('#kseoulpins .pin').count(), 'title': page.locator('#listTitle').inner_text()}
    page.locator('#kFilters .chip[data-kf="all"]').click(); page.wait_for_timeout(200)
    # japan tab
    page.locator('#regionTabs .rtab[data-region="jp"]').click(); page.wait_for_timeout(400)
    load_images(page)
    page.evaluate("window.scrollTo(0, 0)")
    page.screenshot(path=str(SHOT / 'map_jp_desktop.png'))
    report['pages'].append({'page': 'map jp desktop', 'pins': page.locator('#opins .pin').count(), 'inset_pins': page.locator('#opinsInset .pin').count(), 'list': page.locator('#spotList .spot-item').count(), 'card': page.locator('.spot-name').inner_text()})
    # iceland tab
    page.locator('#regionTabs .rtab[data-region="isl"]').click(); page.wait_for_timeout(400)
    load_images(page)
    page.evaluate("window.scrollTo(0, 0)")
    page.screenshot(path=str(SHOT / 'map_isl_desktop.png'))
    report['pages'].append({'page': 'map isl desktop', 'pins': page.locator('#opins .pin').count(), 'inset_pins': page.locator('#opinsInset .pin').count(), 'list': page.locator('#spotList .spot-item').count(), 'card': page.locator('.spot-name').inner_text()})
    # static directory count & static text (JS off check later)
    page.goto(BASE + '/map/', wait_until='networkidle'); page.evaluate("window.scrollTo(0,0)")
    report['dir_items'] = page.locator('.dir-item').count()
    report['dir_sauna_items'] = page.locator('#dir-kr .dir-group:nth-of-type(1) .dir-item').count()
    report['dir_static_h2'] = page.locator('.dir-sec h2').inner_text()
    page.locator('#directory').scroll_into_view_if_needed(); page.wait_for_timeout(300)
    page.screenshot(path=str(SHOT / 'map_directory_desktop.png'))
    # about
    page.goto(BASE + '/about/', wait_until='networkidle'); page.evaluate("window.scrollTo(0,0)")
    load_images(page)
    warm(page, 600)
    fullshot(page, SHOT / 'about_desktop.png')
    page.locator('#partnership').scroll_into_view_if_needed(); page.wait_for_timeout(300)
    page.screenshot(path=str(SHOT / 'about_partnership_desktop.png'))
    report['pages'].append({'page': 'about desktop', 'title': page.title(), 'h1': page.locator('h1').inner_text(), 'overflow': check_overflow(page, 'about-d'), 'broken': check_images(page, 'about-d'), 'collabs': page.locator('.collab').count(), 'email': page.locator('#partnership .partner-box a').inner_text()})
    ctx.close()

    # ---------- No-JS static check (home + map + journal)
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900}, java_script_enabled=False)
    page = ctx.new_page(); attach(page, 'nojs')
    page.goto(BASE + '/map/', wait_until='load')
    nojs = {'map_dir_items': page.locator('.dir-item').count(), 'map_h1': page.locator('h1').inner_text(), 'map_text_has_sisu': '시수하우스' in page.content(), 'map_text_has_jeju': '제주 온쉼' in page.content()}
    page.goto(BASE + '/journal/sompasauna/', wait_until='load')
    nojs['j8_imgs'] = page.locator('.art img').count()
    nojs['j8_text_len'] = page.locator('.art-body-in').inner_text().__len__()
    nojs['j8_author'] = 'Formula for Environmental Intelligence (FEI) · 썬베어' in page.content()
    nojs['j8_date'] = '2026-12-24' in page.content()
    page.goto(BASE + '/', wait_until='load')
    nojs['home_h1'] = page.locator('h1').inner_text()
    nojs['home_cards'] = page.locator('.jcard').count()
    report['nojs'] = nojs
    ctx.close()

    # ---------- Mobile
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    page = ctx.new_page(); attach(page, 'mobile')
    page.goto(BASE + '/', wait_until='networkidle')
    page.evaluate("window.scrollTo(0,0)")
    check_images(page, 'home-m-pre')
    warm(page, 500)
    fullshot(page, DELIV / 'loyly_web_home_mobile.png')
    page.evaluate("window.scrollTo(0,0)")
    page.screenshot(path=str(SHOT / 'home_mobile_fold.png'))
    report['pages'].append({'page': 'home mobile', 'overflow': check_overflow(page, 'home-m'), 'broken': check_images(page, 'home-m'), 'cards': page.locator('.jcard').count()})

    page.goto(BASE + '/journal/sompasauna/', wait_until='networkidle')
    page.evaluate("window.scrollTo(0,0)")
    load_images(page)
    page.screenshot(path=str(DELIV / 'loyly_web_journal8_mobile.png'), full_page=False)
    warm(page, 500)
    fullshot(page, SHOT / 'journal8_mobile_full.png')
    report['pages'].append({'page': 'journal8 mobile', 'overflow': check_overflow(page, 'j8-m'), 'broken': check_images(page, 'j8-m')})

    page.goto(BASE + '/journal/bluelagoon/', wait_until='networkidle')
    page.evaluate("window.scrollTo(0,0)")
    load_images(page)
    warm(page, 500)
    fullshot(page, SHOT / 'journal7_mobile_full.png')
    report['pages'].append({'page': 'journal7 mobile', 'h1': page.locator('h1').inner_text(), 'overflow': check_overflow(page, 'j7-m'), 'broken': check_images(page, 'j7-m')})

    page.goto(BASE + '/map/', wait_until='networkidle'); page.evaluate("window.scrollTo(0,0)"); page.wait_for_timeout(500)
    load_images(page)
    page.screenshot(path=str(SHOT / 'map_mobile.png'), full_page=False)
    report['pages'].append({'page': 'map kr mobile', 'pins': page.locator('#kpins .pin').count(), 'overflow': check_overflow(page, 'map-m'), 'broken': check_images(page, 'map-m')})
    page.screenshot(path=str(SHOT / 'map_mobile_full.png'), full_page=True)
    page.locator('#regionTabs .rtab[data-region="jp"]').click(); page.wait_for_timeout(400)
    load_images(page)
    page.screenshot(path=str(SHOT / 'map_jp_mobile.png'))
    report['pages'].append({'page': 'map jp mobile', 'pins': page.locator('#opins .pin').count(), 'overflow': check_overflow(page, 'map-jp-m')})

    page.goto(BASE + '/about/', wait_until='networkidle'); page.evaluate("window.scrollTo(0,0)")
    load_images(page)
    warm(page, 500)
    fullshot(page, SHOT / 'about_mobile_full.png')
    page.locator('#partnership').scroll_into_view_if_needed(); page.wait_for_timeout(300)
    page.screenshot(path=str(SHOT / 'about_partnership_mobile.png'))
    report['pages'].append({'page': 'about mobile', 'overflow': check_overflow(page, 'about-m'), 'broken': check_images(page, 'about-m')})
    ctx.close()
    browser.close()

srv.shutdown()

print(json.dumps(report, ensure_ascii=False, indent=1))
