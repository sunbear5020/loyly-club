# -*- coding: utf-8 -*-
"""뢰일리 클럽 Oo La Lab 스타일 리디자인 — 로컬 HTTP 서버 + Playwright 검증.

    LD_LIBRARY_PATH=/workspace/.libs/usr/lib/x86_64-linux-gnu python3 projects/loyly-club-web/tools/verify_oola.py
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
SHOT = Path('/workspace/work-loyly-web/shots_oola')
SHOT.mkdir(parents=True, exist_ok=True)
DELIV.mkdir(parents=True, exist_ok=True)

PORT = 8765


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


Handler = functools.partial(Quiet, directory=str(ROOT))
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.ThreadingTCPServer(('127.0.0.1', PORT), Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{PORT}'

report = {'pages': [], 'console': [], 'pageerrors': [], 'broken': [], 'http4xx': [], 'scent': {}, 'forbidden': {}}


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


def check_images(page, label):
    load_images(page)
    bad = page.evaluate("""() => Array.from(document.images).filter(i => !i.complete || i.naturalWidth === 0).map(i => i.currentSrc || i.src)""")
    for b in bad:
        report['broken'].append({'page': label, 'src': b})
    return bad


def check_overflow(page, label):
    return page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")


def scroll_to(page, y):
    page.evaluate("(y) => window.scrollTo(0, y)", y)
    page.wait_for_timeout(350)


def setup(page, label):
    attach(page, label)
    page.add_init_script("document.addEventListener('DOMContentLoaded',()=>{const s=document.createElement('style');s.textContent='html{scroll-behavior:auto!important}';document.head.appendChild(s);});")


with sync_playwright() as p:
    browser = p.chromium.launch()

    # ---------------- Desktop 1440 x 900
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900}, device_scale_factor=1)
    page = ctx.new_page()
    setup(page, 'desktop')

    # HOME
    page.goto(BASE + '/', wait_until='load')
    load_images(page)
    page.wait_for_timeout(500)
    scroll_to(page, 0)
    page.screenshot(path=str(DELIV / 'loyly_oola_home_desktop.png'))
    home = {
        'page': 'home desktop 1440x900',
        'title': page.title(),
        'h1': page.locator('h1').inner_text(),
        'overflow': check_overflow(page, 'home-d'),
        'broken': check_images(page, 'home-d'),
        'tiles': page.locator('.scent-grid .el').count(),
        'dict_items': page.locator('.scent-dictionary .dict-item').count(),
        'cards': page.locator('.jcard').count(),
        'has_hero': page.locator('.hero').count() == 1,
        'has_manifesto': page.locator('.manifesto .mcol').count() == 3,
        'has_scent_table': page.locator('#scent-table').count() == 1,
        'has_journal': page.locator('#journal').count() == 1,
        'jsonld': page.evaluate("Array.from(document.querySelectorAll('script[type=\"application/ld+json\"]')).map(s => JSON.parse(s.textContent)['@type'])"),
        'scent_json_link': page.evaluate("!!document.querySelector('a[href=\"data/scent_elements.json\"]')"),
    }
    report['pages'].append(home)

    # scent element click state (desktop)
    first = page.locator('.scent-grid .el.is-on').get_attribute('data-el')
    page.locator('.scent-grid .el[data-el="gu"]').click()
    page.wait_for_timeout(300)
    gu_state = {
        'first_default': first,
        'selected': page.locator('.scent-grid .el.is-on').get_attribute('data-el'),
        'aria_selected': page.locator('.scent-grid .el[data-el="gu"]').get_attribute('aria-selected'),
        'panel_visible': page.locator('#sd-gu').is_visible(),
        'panel_name': page.locator('#sd-gu .sd-name').inner_text(),
        'panel_source': page.locator('#sd-gu .sd-dl dd').first.inner_text(),
        'panel_stage': page.locator('#sd-gu .sd-stage').inner_text(),
        'panels_visible': page.locator('#scentDetail .sd-panel:not([hidden])').count(),
    }
    page.locator('.scent-grid .el[data-el="hi"]').click()
    page.wait_for_timeout(250)
    gu_state['second_selected'] = page.locator('.scent-grid .el.is-on').get_attribute('data-el')
    gu_state['second_panel_name'] = page.locator('#sd-hi .sd-name').inner_text()
    gu_state['panels_visible_after_second'] = page.locator('#scentDetail .sd-panel:not([hidden])').count()
    # table screenshot with a selected element (연기)
    page.locator('.scent-grid .el[data-el="gu"]').click()
    page.wait_for_timeout(300)
    gy = page.evaluate("Math.round(document.querySelector('.scent-grid').getBoundingClientRect().top + window.scrollY - 300)")
    scroll_to(page, gy)
    page.screenshot(path=str(DELIV / 'loyly_oola_table_desktop.png'))
    report['scent']['desktop'] = gu_state

    # MAP desktop
    page.goto(BASE + '/map/', wait_until='load')
    load_images(page)
    page.wait_for_timeout(500)
    scroll_to(page, 0)
    page.screenshot(path=str(SHOT / 'map_top_desktop.png'))
    map_d = {
        'page': 'map desktop 1440x900',
        'title': page.title(),
        'overflow': check_overflow(page, 'map-d'),
        'broken': check_images(page, 'map-d'),
        'pins_kr': page.locator('#kpins .pin').count(),
        'pins_seoul': page.locator('#kseoulpins .pin').count(),
        'dir_items': page.locator('.dir-item').count(),
        'has_svg': page.locator('svg#kmap .land').count() > 0,
    }
    target = page.locator('#kpins .pin:not(.is-on)').first
    tname = target.get_attribute('aria-label')
    target.locator('.dot').click()
    page.wait_for_timeout(300)
    map_d['pin_click'] = {'target': tname, 'card': page.locator('.spot-name').inner_text()}
    page.locator('#kFilters .chip[data-kf="sauna"]').click()
    page.wait_for_timeout(300)
    map_d['filter_sauna'] = {'list': page.locator('#spotList .spot-item').count(), 'pins_kr': page.locator('#kpins .pin').count()}
    page.locator('#kFilters .chip[data-kf="all"]').click()
    page.wait_for_timeout(200)
    page.locator('#regionTabs .rtab[data-region="jp"]').click()
    page.wait_for_timeout(500)
    load_images(page)
    map_d['jp_tab'] = {'pins': page.locator('#opins .pin').count(), 'list': page.locator('#spotList .spot-item').count(), 'card': page.locator('.spot-name').inner_text()}
    page.evaluate("() => { const el = document.querySelector('.map-shell'); window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 80); }")
    page.wait_for_timeout(350)
    page.screenshot(path=str(SHOT / 'map_jp_desktop.png'))
    map_d['overflow_after'] = check_overflow(page, 'map-d2')
    report['pages'].append(map_d)

    # JOURNAL /journal/sompasauna/
    page.goto(BASE + '/journal/sompasauna/', wait_until='load')
    load_images(page)
    page.wait_for_timeout(500)
    scroll_to(page, 0)
    page.screenshot(path=str(SHOT / 'journal_sompasauna_top_desktop.png'))
    scroll_to(page, 900)
    page.screenshot(path=str(SHOT / 'journal_sompasauna_body_desktop.png'))
    j_d = {
        'page': 'journal sompasauna desktop 1440x900',
        'title': page.title(),
        'h1': page.locator('h1').inner_text(),
        'overflow': check_overflow(page, 'j-d'),
        'broken': check_images(page, 'j-d'),
        'imgs': page.locator('.art img').count(),
        'body_text_len': len(page.locator('.art-body-in').inner_text()),
        'bg_body': page.evaluate("getComputedStyle(document.querySelector('.art-body')).backgroundColor"),
        'bg_head': page.evaluate("getComputedStyle(document.querySelector('.art-head')).backgroundColor"),
        'jsonld': page.evaluate("Array.from(document.querySelectorAll('script[type=\"application/ld+json\"]')).map(s => JSON.parse(s.textContent)['@type'])"),
    }
    report['pages'].append(j_d)

    # ABOUT + partnership
    page.goto(BASE + '/about/', wait_until='load')
    page.wait_for_timeout(500)
    scroll_to(page, 0)
    page.locator('#partnership').scroll_into_view_if_needed()
    page.wait_for_timeout(300)
    page.screenshot(path=str(SHOT / 'about_partnership_desktop.png'))
    about_d = {
        'page': 'about desktop 1440x900',
        'title': page.title(),
        'overflow': check_overflow(page, 'about-d'),
        'broken': check_images(page, 'about-d'),
        'collabs': page.locator('.collab').count(),
        'email': page.locator('#partnership .partner-box a').inner_text(),
    }
    report['pages'].append(about_d)
    ctx.close()

    # ---------------- Mobile 390 x 844
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    page = ctx.new_page()
    setup(page, 'mobile')
    page.goto(BASE + '/', wait_until='load')
    load_images(page)
    page.wait_for_timeout(500)
    scroll_to(page, 0)
    page.screenshot(path=str(DELIV / 'loyly_oola_home_mobile.png'))
    m_home = {
        'page': 'home mobile 390x844',
        'title': page.title(),
        'overflow': check_overflow(page, 'home-m'),
        'broken': check_images(page, 'home-m'),
        'tiles': page.locator('.scent-grid .el').count(),
        'dict_items': page.locator('.scent-dictionary .dict-item').count(),
        'cards': page.locator('.jcard').count(),
        'h1': page.locator('h1').inner_text(),
    }
    report['pages'].append(m_home)

    # mobile scent click
    my = page.evaluate("Math.round(document.querySelector('#scent-table').getBoundingClientRect().top + window.scrollY)")
    scroll_to(page, my + 200)
    page.screenshot(path=str(SHOT / 'home_mobile_scent.png'))
    page.locator('.scent-grid .el[data-el="ge"]').click()
    page.wait_for_timeout(900)
    m_scent = {
        'selected': page.locator('.scent-grid .el.is-on').get_attribute('data-el'),
        'panel_visible': page.locator('#sd-ge').is_visible(),
        'panel_name': page.locator('#sd-ge .sd-name').inner_text(),
        'panels_visible': page.locator('#scentDetail .sd-panel:not([hidden])').count(),
        'scrolled_to_detail': abs(page.evaluate("document.getElementById('scentDetail').getBoundingClientRect().top") - 74) < 260,
        'overflow_after': check_overflow(page, 'home-m2'),
    }
    page.screenshot(path=str(SHOT / 'home_mobile_click.png'))
    report['scent']['mobile'] = m_scent

    # mobile map
    page.goto(BASE + '/map/', wait_until='load')
    load_images(page)
    page.wait_for_timeout(500)
    scroll_to(page, 0)
    page.screenshot(path=str(SHOT / 'map_top_mobile.png'))
    m_map = {
        'page': 'map mobile 390x844',
        'overflow': check_overflow(page, 'map-m'),
        'broken': check_images(page, 'map-m'),
        'pins_kr': page.locator('#kpins .pin').count(),
        'dir_items': page.locator('.dir-item').count(),
    }
    report['pages'].append(m_map)

    # mobile journal
    page.goto(BASE + '/journal/sompasauna/', wait_until='load')
    load_images(page)
    page.wait_for_timeout(500)
    scroll_to(page, 0)
    page.screenshot(path=str(SHOT / 'journal_sompasauna_top_mobile.png'))
    m_j = {
        'page': 'journal sompasauna mobile 390x844',
        'overflow': check_overflow(page, 'j-m'),
        'broken': check_images(page, 'j-m'),
        'imgs': page.locator('.art img').count(),
        'h1': page.locator('h1').inner_text(),
    }
    report['pages'].append(m_j)
    ctx.close()

    # ---------------- No-JS check
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900}, java_script_enabled=False)
    page = ctx.new_page()
    attach(page, 'nojs')
    page.goto(BASE + '/', wait_until='load')
    nojs = {
        'home_tiles': page.locator('.scent-grid .el').count(),
        'home_dict_items': page.locator('.scent-dictionary .dict-item').count(),
        'home_default_panel_visible': page.locator('#sd-pi').is_visible(),
        'home_cards': page.locator('.jcard').count(),
        'home_has_gu_source_in_static': '자작나무 껍질 타르' in page.content(),
    }
    page.goto(BASE + '/map/', wait_until='load')
    nojs['map_dir_items'] = page.locator('.dir-item').count()
    nojs['map_has_svg'] = page.locator('svg#kmap .land').count() > 0
    page.goto(BASE + '/journal/sompasauna/', wait_until='load')
    nojs['journal_imgs'] = page.locator('.art img').count()
    report['nojs'] = nojs
    ctx.close()

    browser.close()

srv.shutdown()

# ---------------- forbidden phrases (built HTML)
bad_terms = ['여덟 편', '여덟편', '월·목', '월, 목', '월요일과 목요일', '매주 월요일과', '8편의 기록', '8편']
found = {}
for pth in list(ROOT.glob('*.html')) + list(ROOT.glob('*/*.html')) + list(ROOT.glob('*/*/*.html')):
    try:
        t = pth.read_text(encoding='utf-8')
    except Exception:
        continue
    for term in bad_terms:
        if term in t:
            found.setdefault(term, []).append(str(pth.relative_to(ROOT)))
report['forbidden'] = found

print(json.dumps(report, ensure_ascii=False, indent=1))
Path('/workspace/work-loyly-web/verify_oola_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
