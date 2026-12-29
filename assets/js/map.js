/* 뢰일리 클럽 — 사우나 지도 (한국·일본·중국·대만·아이슬란드·뉴질랜드)
   미니앱의 SVG 벡터 지도·핀 투영·흩어 놓기(spread)와 데이터를 그대로 이어받았습니다. */
(function () {
  'use strict';
  var D = window.LOYLY;
  if (!D) return;

  var $ = function (s) { return document.querySelector(s); };
  var $$ = function (s) { return Array.prototype.slice.call(document.querySelectorAll(s)); };
  var ASSETS = document.body.getAttribute('data-assets') || '../assets/';

  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function won(n) { return Number(n).toLocaleString('ko-KR'); }
  function asset(p) { return ASSETS + p; }

  var WHO = { solo: '혼자', couple: '커플', family: '가족·단체' };
  var DRESS = { swim: '수영복 필수', gown: '사우나복·가운', nude: '전통탕(나체)', check: '복장 안내 확인 전' };
  var CONF = { ok: '확인', guide: '안내', none: '확인 전', demo: '예시' };
  var KIND_LABEL = { sauna: '사우나', forest: '휴양림', onsen: '온천', hotel: '스파 호텔', spring: '온천', trek: '트레킹', camp: '캠핑' };
  var OWN_CLS = { '국립': 'nat', '공립': 'pub', '사립': 'pri' };
  var GROUP_LABEL = { all: '전체', sauna: '프라이빗 사우나', forest: '자연휴양림', onsen: '온천', hotel: '스파 호텔', trek: '트레킹', camp: '캠핑' };
  var OV_KIND = { onsen: '온천', sauna: '사우나', spa: '스파호텔' };
  var CCNAME = { kr: '한국', jp: '일본', cn: '중국', tw: '대만', isl: '아이슬란드', nz: '뉴질랜드' };

  /* ---------------- search ---------------- */
  function norm(s) { return String(s == null ? '' : s).toLowerCase().replace(/\s+/g, ' ').trim(); }
  function qTokens() { return state.q ? state.q.split(' ').filter(Boolean) : []; }
  function searchText(o) {
    var parts = [o.name, o.local, o.area, o.region, o.feature, o.water, o.hours, o.fee, o.note, o.address, o.why, o.src, o.caption, o.catLabel, o.ownership, o.camp_type, o.difficulty, o.duration, o.season, o.booking_info, o.highlight, o.official_label];
    if (o.kind) parts.push(KIND_LABEL[o.kind] || OV_KIND[o.kind] || '');
    if (o.type === 'spring') parts.push('온천지구 온천');
    (o.specs || []).forEach(function (s) { parts.push(s.k, s.v); });
    (o.hl || []).forEach(function (h) { parts.push(h.k, h.d); });
    return norm(parts.filter(Boolean).join(' '));
  }
  function matchesQ(o) {
    var t = qTokens();
    if (!t.length) return true;
    var h = searchText(o);
    for (var i = 0; i < t.length; i++) { if (h.indexOf(t[i]) === -1) return false; }
    return true;
  }

  function kakaoMap(p) {
    return p.lat && p.lng
      ? 'https://map.kakao.com/link/map/' + encodeURIComponent(p.name) + ',' + p.lat + ',' + p.lng
      : 'https://map.kakao.com/link/search/' + encodeURIComponent(p.name);
  }
  function kakaoTo(p) {
    return p.lat && p.lng
      ? 'https://map.kakao.com/link/to/' + encodeURIComponent(p.name) + ',' + p.lat + ',' + p.lng
      : 'https://map.kakao.com/link/search/' + encodeURIComponent(p.name);
  }
  function gSearchUrl(p) { return 'https://www.google.com/maps/search/?api=1&query=' + p.lat + ',' + p.lng; }
  function gDirUrl(p) { return 'https://www.google.com/maps/dir/?api=1&destination=' + p.lat + ',' + p.lng; }

  function durLine(p) {
    if (p.durLabel) return p.durLabel;
    if (p.stay) return '1박';
    if (!p.mins) return '이용 시간 확인';
    return p.mins + '분';
  }
  function priceLine(p) {
    if (!p.price) return '요금 확인 전';
    if (p.unit === '1인') return won(p.price) + '원 / 1인 · ' + durLine(p);
    if (p.unit === '1박') return won(p.price) + '원~ / 1박';
    return won(p.price) + '원 / 1팀 · ' + durLine(p);
  }

  /* ---------------- booking helpers ---------------- */
  // booking_url · booking_type 필드가 있으면 우선 사용하고, 기존 bookUrl/official/url/link/website 를 매핑한다.
  function bookingUrl(e) {
    if (!e) return '';
    var u = e.booking_url || e.bookUrl || e.url || e.link || e.website || e.official || '';
    return String(u).trim();
  }
  function bookingType(e) {
    if (!e) return 'none';
    if (e.booking_type) return String(e.booking_type).toLowerCase();
    var u = bookingUrl(e);
    if (e.booking_url || e.bookUrl || e.url || e.link || e.website) return 'direct';
    if (u) return 'official';
    return e.bookable ? 'direct' : 'none';
  }
  function hasBooking(e) {
    return !!(bookingUrl(e) || (e && e.bookable === true));
  }
  function bookingLabel(e) {
    var u = bookingUrl(e);
    var t = bookingType(e);
    if (!u) return '정보 보기 →';
    if (t === 'naver' || /booking\.naver\.com|naver\.me/i.test(u)) return '네이버 예약 →';
    if (t === 'direct' || t === 'partner') return '예약 바로가기 →';
    if (t === 'official') return '공식 사이트 →';
    return '예약·문의 →';
  }
  function bookingRel(e) {
    return 'noopener' + (e && e.sponsored ? ' sponsored' : '');
  }
  function dirAnchor(e) {
    return '#place-' + encodeURIComponent(e && e.id ? e.id : '');
  }
  function badgesHTML(e) {
    var out = '';
    if (e && e.featured) out += '<span class="badge badge--featured">추천</span>';
    if (e && e.sponsored) out += '<span class="badge badge--sponsored">스폰서</span>';
    return out ? '<span class="spot-badges">' + out + '</span>' : '';
  }
  function bookingAnchor(e, cls) {
    var u = bookingUrl(e);
    if (u) {
      return '<a class="' + cls + '" href="' + esc(u) + '" target="_blank" rel="' + bookingRel(e) + '">' + bookingLabel(e) + '</a>';
    }
    return '<a class="' + cls + '" href="' + dirAnchor(e) + '">정보 보기 →</a>';
  }

  /* ---------------- state ---------------- */
  var state = { region: 'kr', kf: 'all', jp: 'all', camp: '전체', krRegion: 'all', sel: null, q: '', bookOnly: false, garea: false };
  var KR_REGION_NAME = { seoul: '서울', gyeonggi: '경기', gangwon: '강원', jeju: '제주', busan: '부산', incheon: '인천', chungnam: '충남', chungbuk: '충북', gyeongnam: '경남', gyeongbuk: '경북', jeonnam: '전남', jeonbuk: '전북', daejeon: '대전', daegu: '대구', gwangju: '광주', ulsan: '울산', sejong: '세종' };
  function krRegionOf(e) { return String(e.area || '').split(' ')[0]; }
  function syncKrPicker() {
    $$('#krRegionPicker [data-kr-region]').forEach(function (el) {
      var on = el.getAttribute('data-kr-region') === state.krRegion;
      el.classList.toggle('is-on', on);
      el.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    var st = $('#krRegionStatus');
    if (st) {
      var n = KALL.filter(function (e) { return state.krRegion === 'all' || krRegionOf(e) === KR_REGION_NAME[state.krRegion]; }).length;
      st.textContent = (state.krRegion === 'all' ? '전국' : KR_REGION_NAME[state.krRegion]) + ' ' + n + '곳을 표시하고 있습니다.';
    }
    var link = $('#krRegionPageLink'), picker = $('#krRegionPicker');
    if (link && picker) {
      var pages = (picker.getAttribute('data-page-slugs') || '').split(',');
      if (state.krRegion !== 'all' && pages.indexOf(state.krRegion) >= 0) {
        link.href = '../guide/' + state.krRegion + '-sauna/';
        link.textContent = KR_REGION_NAME[state.krRegion] + ' 추천 페이지 ↗';
        link.setAttribute('aria-label', KR_REGION_NAME[state.krRegion] + ' 지역 사우나 추천 페이지');
        link.hidden = false;
      } else { link.hidden = true; }
    }
  }

  /* ---------------- Korea geometry ---------------- */
  var KM = D.korea.map, SEO = D.korea.seo;
  function proj(lat, lng) {
    return [KM.pad + ((lng - KM.minlon) * KM.k) * KM.S, KM.pad + (KM.maxlat - lat) * KM.S];
  }
  function inSeoul(s) {
    return s.lat >= SEO.minlat && s.lat <= SEO.maxlat && s.lng >= SEO.minlon && s.lng <= SEO.maxlon;
  }
  function projS(lat, lng) {
    var W = 180, H = 146, pd = 9;
    return [pd + ((lng - SEO.minlon) / (SEO.maxlon - SEO.minlon)) * (W - pd * 2),
            pd + ((SEO.maxlat - lat) / (SEO.maxlat - SEO.minlat)) * (H - pd * 2)];
  }
  function spread(pts, MIN) {
    for (var it = 0; it < 320; it++) {
      var moved = false;
      for (var i = 0; i < pts.length; i++) {
        for (var j = i + 1; j < pts.length; j++) {
          var dx = pts[j].x - pts[i].x, dy = pts[j].y - pts[i].y;
          var d = Math.sqrt(dx * dx + dy * dy);
          if (d < MIN) {
            if (d < 0.01) { var ang = ((i * 67 + j * 131) % 360) * Math.PI / 180; dx = Math.cos(ang); dy = Math.sin(ang); d = 1; }
            var push = (MIN - d) / 2 + 0.12;
            var ux = dx / d, uy = dy / d;
            pts[i].x -= ux * push; pts[i].y -= uy * push;
            pts[j].x += ux * push; pts[j].y += uy * push;
            moved = true;
          }
        }
      }
      if (!moved) break;
    }
    return pts;
  }

  function hasGeo(e) {
    return e && e.lat != null && e.lng != null && !(Number(e.lat) === 0 && Number(e.lng) === 0);
  }

  function kAll() {
    var out = [];
    D.places.forEach(function (p) {
      var e = {};
      for (var k in p) e[k] = p[k];
      e.kind = p.cat; e.group = p.cat; e.type = 'place';
      out.push(e);
    });
    D.springs.forEach(function (s) {
      var e = {};
      for (var k in s) e[k] = s[k];
      e.kind = 'spring'; e.group = 'onsen'; e.type = 'spring';
      out.push(e);
    });
    (D.trekking || []).forEach(function (t) {
      var e = {};
      for (var k in t) e[k] = t[k];
      e.kind = 'trek'; e.group = 'trek'; e.type = 'trek'; e.catLabel = '트레킹 코스';
      out.push(e);
    });
    (D.camping || []).forEach(function (c) {
      var e = {};
      for (var k in c) e[k] = c[k];
      e.kind = 'camp'; e.group = 'camp'; e.type = 'camp'; e.catLabel = '캠핑 · ' + c.ownership;
      out.push(e);
    });
    return out;
  }
  var KALL = kAll();
  function kFiltered() {
    return KALL.filter(function (e) {
      return (state.krRegion === 'all' || krRegionOf(e) === KR_REGION_NAME[state.krRegion])
        && (state.kf === 'all' || e.group === state.kf)
        && (state.kf !== 'camp' || state.camp === '전체' || e.ownership === state.camp)
        && matchesQ(e) && (!state.bookOnly || hasBooking(e));
    });
  }
  function kSpots() {
    var vis = kFiltered();
    var main = [], metro = [], rest = [];
    vis.forEach(function (e) {
      if (!hasGeo(e)) { rest.push(e); return; }
      if (inSeoul(e)) {
        var xy = projS(e.lat, e.lng);
        metro.push({ e: e, x: xy[0], y: xy[1] });
      } else {
        var xy2 = proj(e.lat, e.lng);
        main.push({ e: e, x: xy2[0], y: xy2[1] });
      }
    });
    spread(main, 13);
    spread(metro, 15);
    return { main: main, metro: metro, rest: rest };
  }

  /* ---------------- Kakao Maps (국내 인터랙티브 지도) ---------------- */
  var MCFG = window.LOYLY_MAP_CONFIG || {};
  var KAKAO_SDK_URL = 'https://dapi.kakao.com/v2/maps/sdk.js';
  var KAKAO_LEVEL_FIT = 12;
  var KAKAO_LEVEL_PLACE = 5;
  var kakaoState = { status: 'idle', map: null, overlays: [], sig: '', needFit: false, pendingPan: null, timer: null };

  function hasKakaoSdk() {
    return !!(window.kakao && window.kakao.maps
      && typeof window.kakao.maps.Map === 'function' && typeof window.kakao.maps.LatLng === 'function');
  }
  // autoload=false 로더 스크립트만 불러온 상태 — kakao.maps.load(cb) 전에는 Map·LatLng 이 아직 없다.
  function hasKakaoLoader() {
    return !!(window.kakao && window.kakao.maps && typeof window.kakao.maps.load === 'function');
  }
  function kakaoReady() { return kakaoState.status === 'ready' && !!kakaoState.map; }

  function setKakaoNote(msg) {
    var n = document.getElementById('kmapFallbackNote');
    if (!n) return;
    n.textContent = msg || '';
    n.hidden = !msg;
  }

  function showKakaoUi() {
    var wrap = document.getElementById('kakaoWrap');
    var fb = document.getElementById('kmapFallback');
    var ready = kakaoReady();
    if (wrap) wrap.hidden = !ready;
    if (fb) fb.hidden = ready;
    if (ready) setKakaoNote('');
    else if (kakaoState.status === 'loading') setKakaoNote('카카오맵을 불러오는 중… 잠시만 기다려 주세요.');
    else if (kakaoState.status === 'failed') setKakaoNote('카카오맵을 불러오지 못해 기본 벡터 지도로 표시합니다.');
    else setKakaoNote('');
  }

  function kakaoFail() {
    if (kakaoState.status === 'ready') return;
    kakaoState.status = 'failed';
    if (kakaoState.timer) { clearTimeout(kakaoState.timer); kakaoState.timer = null; }
    showKakaoUi();
    if (state.region === 'kr') renderKorea();
  }

  function initKakao() {
    var el = document.getElementById('kakaoMap');
    if (!el || !hasKakaoSdk()) throw new Error('kakao map unavailable');
    var KM = window.kakao.maps;
    if (!kakaoState.map) {
      kakaoState.map = new KM.Map(el, { center: new KM.LatLng(36.35, 127.75), level: KAKAO_LEVEL_FIT });
      if (kakaoState.map.setMinLevel) kakaoState.map.setMinLevel(1);
      if (kakaoState.map.setMaxLevel) kakaoState.map.setMaxLevel(14);
    }
    kakaoState.status = 'ready';
    kakaoState.sig = '';
    showKakaoUi();
    if (state.region === 'kr') {
      if (kakaoState.map.relayout) kakaoState.map.relayout();
      renderKorea();
      if (kakaoState.pendingPan) {
        var pid = kakaoState.pendingPan;
        kakaoState.pendingPan = null;
        panKakaoTo(pid, true);
      } else {
        fitKakao();
      }
    } else {
      kakaoState.needFit = true;
    }
  }

  function loadKakao() {
    if (kakaoState.status === 'loading' || kakaoState.status === 'ready') return;
    var key = String(MCFG.kakaoKey || '').trim();
    if (!key) { kakaoFail(); return; }
    kakaoState.status = 'loading';
    showKakaoUi();
    var settled = false;
    function fail() { if (settled) return; settled = true; kakaoFail(); }
    kakaoState.timer = setTimeout(fail, 9000);
    function boot() {
      if (settled) return;
      try {
        if (!hasKakaoLoader()) { fail(); return; }
        window.kakao.maps.load(function () {
          if (settled) return;
          try {
            if (!hasKakaoSdk()) throw new Error('kakao map api missing');
            initKakao();
            settled = true;
            if (kakaoState.timer) { clearTimeout(kakaoState.timer); kakaoState.timer = null; }
          } catch (err) { fail(); }
        });
      } catch (err) { fail(); }
    }
    if (hasKakaoLoader()) { boot(); return; }
    var s = document.createElement('script');
    s.id = 'kakaoSdk';
    s.async = true;
    s.src = KAKAO_SDK_URL + '?appkey=' + encodeURIComponent(key) + '&autoload=false';
    s.addEventListener('load', boot);
    s.addEventListener('error', fail);
    document.head.appendChild(s);
  }

  function activateKakao() {
    if (state.region !== 'kr') return;
    if (kakaoReady()) {
      if (kakaoState.map.relayout) kakaoState.map.relayout();
      if (kakaoState.needFit) { kakaoState.needFit = false; fitKakao(); }
    } else if (kakaoState.status === 'idle') {
      loadKakao();
    }
  }

  function kpinShape(kind) {
    if (kind === 'sauna') return '<rect class="kpin-dot" x="-4.6" y="-4.6" width="9.2" height="9.2" rx="1.7"/>';
    if (kind === 'forest') return '<path class="kpin-dot" d="M0 -5.9 L5.2 4 L-5.2 4 Z"/>';
    if (kind === 'hotel') return '<rect class="kpin-dot" x="-3.9" y="-3.9" width="7.8" height="7.8" transform="rotate(45)"/>';
    if (kind === 'trek') return '<path class="kpin-dot" d="M0 -6 L5.6 3.6 L-5.6 3.6 Z"/>';
    if (kind === 'camp') return '<path class="kpin-dot" d="M0 -5.6 L5.2 -1.4 L3.6 4.8 L-3.6 4.8 L-5.2 -1.4 Z"/>';
    return '<circle class="kpin-dot" r="4.4"/>';
  }
  function kpinHTML(e, on) {
    var kind = e.kind === 'spring' ? 'spring' : e.kind;
    return '<svg viewBox="-10 -10 20 20" aria-hidden="true" focusable="false"><circle class="kpin-halo" r="9"/>'
      + kpinShape(kind) + '</svg>'
      + (on ? '<span class="kpin-label">' + esc(e.name) + '</span>' : '');
  }

  function syncKakao(entries, sel) {
    if (!kakaoReady() || state.region !== 'kr') return;
    var geo = entries.filter(hasGeo);
    var sig = (sel || '') + '|' + geo.map(function (e) { return e.id; }).join(',');
    if (sig !== kakaoState.sig) {
      kakaoState.sig = sig;
      var KM = window.kakao.maps;
      kakaoState.overlays.forEach(function (ov) { ov.setMap(null); });
      kakaoState.overlays = [];
      geo.forEach(function (e) {
        var on = e.id === sel;
        var el = document.createElement('button');
        el.type = 'button';
        el.className = 'kpin kpin--' + (e.kind === 'spring' ? 'spring' : e.kind) + (on ? ' is-on' : '');
        el.setAttribute('data-kpin', e.id);
        el.setAttribute('aria-label', e.name + ' — ' + (e.catLabel || KIND_LABEL[e.kind] || '') + (on ? ' (선택됨)' : ''));
        el.innerHTML = kpinHTML(e, on);
        var ov = new KM.CustomOverlay({
          position: new KM.LatLng(Number(e.lat), Number(e.lng)),
          content: el,
          xAnchor: 0.5,
          yAnchor: 0.5,
          zIndex: on ? 30 : 1
        });
        ov.setMap(kakaoState.map);
        kakaoState.overlays.push(ov);
      });
    }
    var cnt = document.getElementById('kakaoCount');
    if (cnt) cnt.textContent = geo.length + '곳 표시';
  }

  function fitKakao() {
    if (!kakaoReady()) return;
    var list = kFiltered().filter(hasGeo);
    if (!list.length) return;
    var KM = window.kakao.maps;
    if (list.length === 1) {
      kakaoState.map.setLevel(7);
      kakaoState.map.panTo(new KM.LatLng(Number(list[0].lat), Number(list[0].lng)));
      return;
    }
    var bounds = new KM.LatLngBounds();
    list.forEach(function (e) { bounds.extend(new KM.LatLng(Number(e.lat), Number(e.lng))); });
    kakaoState.map.setBounds(bounds);
  }

  function panKakaoTo(id, zoom) {
    if (!kakaoReady()) { kakaoState.pendingPan = id; return; }
    var e = KALL.filter(function (x) { return x.id === id; })[0];
    if (!e || !hasGeo(e)) return;
    var KM = window.kakao.maps;
    var map = kakaoState.map;
    if (zoom && map.getLevel() > KAKAO_LEVEL_PLACE) map.setLevel(KAKAO_LEVEL_PLACE, { animate: true });
    map.panTo(new KM.LatLng(Number(e.lat), Number(e.lng)));
  }

  /* ---------------- Google Maps embed (해외 국가) ---------------- */
  var GMAP_BASE = 'https://maps.google.com/maps';
  var GMAP_PLACE_ZOOM = 12;
  var gmapState = { key: '', loaded: false, dead: false, timer: null };

  function gmapSrc(lat, lng, z) {
    return GMAP_BASE + '?q=' + Number(lat).toFixed(5) + ',' + Number(lng).toFixed(5) + '&z=' + z + '&output=embed&hl=ko';
  }
  function ovAreaView(cc) {
    var pts = D.overseas.filter(function (o) { return o.country === cc && hasGeo(o); });
    if (!pts.length) return null;
    var minLat = 90, maxLat = -90, minLng = 180, maxLng = -180;
    pts.forEach(function (o) {
      var la = Number(o.lat), ln = Number(o.lng);
      if (la < minLat) minLat = la;
      if (la > maxLat) maxLat = la;
      if (ln < minLng) minLng = ln;
      if (ln > maxLng) maxLng = ln;
    });
    var lonSpan = maxLng - minLng;
    var z = lonSpan > 20 ? 4 : lonSpan > 8 ? 5 : lonSpan > 3 ? 6 : lonSpan > 1.3 ? 7 : 8;
    return { lat: (minLat + maxLat) / 2, lng: (minLng + maxLng) / 2, z: z, n: pts.length };
  }
  function showGmapFallback(dead) {
    var w = document.getElementById('gmapWrap');
    var s = document.getElementById('ovSvgWrap');
    var n = document.getElementById('gmapFallbackNote');
    if (w) w.hidden = !!dead;
    if (s) s.hidden = !dead;
    if (n) { n.hidden = !dead; n.textContent = dead ? '구글맵을 불러오지 못해 기본 벡터 지도로 표시합니다.' : ''; }
  }
  function showGmapLoading(on) {
    var l = document.getElementById('gmapLoading');
    if (l) l.hidden = !on;
  }
  function setGmapButtons(area) {
    var p = document.getElementById('gmapPlace'), a = document.getElementById('gmapArea');
    if (p) { p.classList.toggle('is-on', !area); p.setAttribute('aria-pressed', !area ? 'true' : 'false'); }
    if (a) { a.classList.toggle('is-on', area); a.setAttribute('aria-pressed', area ? 'true' : 'false'); }
  }
  function updateGmap(cc, sel) {
    var frame = document.getElementById('gmapFrame');
    if (!frame) return;
    if (!gmapState.dead && navigator.onLine === false) gmapState.dead = true;
    showGmapFallback(gmapState.dead);
    if (gmapState.dead) return;
    var view = ovAreaView(cc);
    var area = !!state.garea && !!view;
    setGmapButtons(area);
    var lat, lng, z, label, title;
    if (area) {
      lat = view.lat; lng = view.lng; z = view.z;
      label = CCNAME[cc] + ' 전체 · ' + view.n + '곳';
      title = CCNAME[cc] + ' 온천·사우나 지역 전체 — 구글맵';
    } else if (sel) {
      lat = sel.lat; lng = sel.lng; z = GMAP_PLACE_ZOOM;
      label = CCNAME[cc] + ' · ' + sel.name;
      title = CCNAME[cc] + ' · ' + sel.name + ' 위치 — 구글맵';
    } else if (view) {
      lat = view.lat; lng = view.lng; z = view.z;
      label = CCNAME[cc] + ' 전체 · ' + view.n + '곳';
      title = CCNAME[cc] + ' 온천·사우나 — 구글맵';
    } else {
      return;
    }
    var src = gmapSrc(lat, lng, z);
    var lbl = document.getElementById('gmapLabel');
    if (lbl) lbl.textContent = label;
    frame.title = title;
    if (src === gmapState.key) return;
    gmapState.key = src;
    gmapState.loaded = false;
    showGmapLoading(true);
    frame.src = src;
    if (gmapState.timer) clearTimeout(gmapState.timer);
    gmapState.timer = setTimeout(function () {
      if (gmapState.loaded) return;
      gmapState.dead = true;
      showGmapLoading(false);
      showGmapFallback(true);
      if (state.region !== 'kr') renderOverseas();
    }, 12000);
  }
  var gmapFrameEl = document.getElementById('gmapFrame');
  if (gmapFrameEl) gmapFrameEl.addEventListener('load', function () {
    if (!gmapState.key) return;
    gmapState.loaded = true;
    if (gmapState.timer) { clearTimeout(gmapState.timer); gmapState.timer = null; }
    showGmapLoading(false);
    showGmapFallback(false);
  });

  /* ---------------- pins ---------------- */
  function pinShape(kind) {
    if (kind === 'sauna') return '<rect class="dot" x="-2.9" y="-2.9" width="5.8" height="5.8" rx="1.1"/>';
    if (kind === 'forest') return '<path class="dot" d="M0 -3.9 L3.4 2.7 L-3.4 2.7 Z"/>';
    if (kind === 'hotel') return '<rect class="dot" x="-2.5" y="-2.5" width="5" height="5" transform="rotate(45)"/>';
    if (kind === 'trek') return '<path class="dot" d="M0 -4 L3.7 2.4 L-3.7 2.4 Z"/>';
    if (kind === 'camp') return '<path class="dot" d="M0 -3.8 L3.4 -0.9 L2.4 3.2 L-2.4 3.2 L-3.4 -0.9 Z"/>';
    return '<circle class="dot" r="2.9"/>';
  }
  function pinHTML(e, x, y, right) {
    x = +x; y = +y;
    var on = state.sel === e.id;
    var lx = right ? -8 : 8;
    return '<g class="pin pin--' + e.kind + (on ? ' is-on' : '') + '" data-id="' + esc(e.id) + '" transform="translate(' + x.toFixed(1) + ' ' + y.toFixed(1) + ')" tabindex="0" role="button" aria-label="' + esc(e.name) + '">'
      + '<circle class="halo" r="' + (on ? 8.2 : 5.8) + '"/>'
      + '<circle class="hit" r="6.5"/>'
      + pinShape(e.kind)
      + (on ? '<text class="plabel" x="' + lx + '" y="2.7" text-anchor="' + (right ? 'end' : 'start') + '">' + esc(e.name) + '</text>' : '')
      + '</g>';
  }

  /* ---------------- cards ---------------- */
  function placeCard(e) {
    var rows = '';
    rows += '<dt>요금</dt><dd>' + esc(priceLine(e)) + '</dd>';
    if (e.cap) rows += '<dt>규모</dt><dd>' + esc(e.cap) + '</dd>';
    (e.specs || []).slice(0, 3).forEach(function (s) {
      rows += '<dt>' + esc(s.k) + '</dt><dd>' + esc(s.v) + '<span class="confd">' + (CONF[s.c] || '') + '</span></dd>';
    });
    (e.hl || []).slice(0, 2).forEach(function (h) {
      rows += '<dt>특장</dt><dd>' + esc(h.k) + ' — ' + esc(h.d) + '</dd>';
    });
    if (e.address) rows += '<dt>주소</dt><dd>' + esc(e.address) + '</dd>';
    if (e.dress) rows += '<dt>복장</dt><dd>' + esc(DRESS[e.dress] || '') + '</dd>';
    var src = [e.imgSrc, e.source ? '자료 · ' + e.source : ''].filter(Boolean).join(' · ');
    var photo = e.img ? '<div class="spot-photo"><img src="' + asset(e.img) + '" alt="' + esc(e.imgAlt || (e.name + ' 사진')) + '" loading="lazy" decoding="async"></div>' : '';
    return photo
      + '<div class="spot-body">'
      + '<div class="spot-k">' + esc(e.region) + ' · ' + esc(e.catLabel || KIND_LABEL[e.kind]) + '</div>'
      + '<h3 class="spot-name">' + esc(e.name) + badgesHTML(e) + '</h3>'
      + '<div class="spot-area">' + esc(e.area) + (hasGeo(e) ? '' : ' · 지도 좌표 확인 전(목록에만 표시)') + '</div>'
      + '<dl class="spot-dl">' + rows + '</dl>'
      + (e.why ? '<p class="spot-cap" style="font-size:12.5px;color:var(--ink2);margin-top:14px">' + esc(e.why) + '</p>' : '')
      + '<div class="spot-acts">'
      + bookingAnchor(e, 'linkout linkout--main linkout--book')
      + '<a class="linkout" href="' + kakaoTo(e) + '" target="_blank" rel="noopener">카카오맵 길찾기 ↗</a>'
      + '<a class="linkout" href="' + kakaoMap(e) + '" target="_blank" rel="noopener">카카오맵에서 보기 ↗</a>'
      + '</div>'
      + (src ? '<p class="spot-cap">' + esc(src) + '</p>' : '')
      + '</div>';
  }

  function springCard(e) {
    return '<div class="spot-body">'
      + '<div class="spot-k">' + esc(e.region) + ' · 온천지구</div>'
      + '<h3 class="spot-name">' + esc(e.name) + badgesHTML(e) + '</h3>'
      + '<div class="spot-area">' + esc(e.area) + '</div>'
      + '<dl class="spot-dl">'
      + '<dt>온천수</dt><dd>' + esc(e.water) + '<span class="confd">' + (CONF[e.c] || '') + '</span></dd>'
      + '<dt>시설</dt><dd>' + esc(e.fac) + '</dd>'
      + '<dt>복장</dt><dd>' + esc(e.dress === 'nude' ? '전통탕(나체)' : '수영복') + '</dd>'
      + '<dt>한 줄</dt><dd>' + esc(e.note) + '</dd>'
      + '</dl>'
      + '<div class="spot-acts">'
      + bookingAnchor(e, 'linkout linkout--main linkout--book')
      + '<a class="linkout" href="' + kakaoTo(e) + '" target="_blank" rel="noopener">카카오맵 길찾기 ↗</a>'
      + '<a class="linkout" href="' + kakaoMap(e) + '" target="_blank" rel="noopener">카카오맵에서 보기 ↗</a>'
      + '</div>'
      + '</div>';
  }

  function overseasCard(p) {
    function row(k, v) { return v ? '<dt>' + k + '</dt><dd>' + esc(v) + '</dd>' : ''; }
    return '<div class="spot-photo"><img src="' + asset(p.img) + '" alt="' + esc(p.name + ' 사진') + '" loading="lazy" decoding="async"></div>'
      + '<div class="spot-body">'
      + '<div class="spot-k">' + esc(p.region) + ' · ' + (OV_KIND[p.kind] || '온천') + '</div>'
      + '<h3 class="spot-name">' + esc(p.name) + badgesHTML(p) + '</h3>'
      + '<div class="spot-area">' + esc(p.local || '') + ' · ' + esc(p.area || '') + '</div>'
      + '<dl class="spot-dl">'
      + row('물·시설', p.water) + row('특징', p.feature) + row('시간', p.hours) + row('요금', p.fee)
      + row('주소', p.address) + row('메모', p.note) + row('출처', p.src)
      + '</dl>'
      + '<div class="spot-acts">'
      + bookingAnchor(p, 'linkout linkout--main linkout--book')
      + '<a class="linkout" href="' + gDirUrl(p) + '" target="_blank" rel="noopener">구글맵 길찾기 ↗</a>'
      + '<a class="linkout" href="' + gSearchUrl(p) + '" target="_blank" rel="noopener">구글맵 위치 보기 ↗</a>'
      + '</div>'
      + (p.caption ? '<p class="spot-cap">' + esc(p.caption) + '</p>' : '')
      + '</div>';
  }

  function nearHtml(e) {
    var arr = e.nearby_sauna || [];
    if (!arr.length) return '';
    return '<p class="spot-near"><b>가까운 사우나·온천</b> ' + arr.map(function (n) {
      return '<button type="button" class="near-link" data-goto="' + esc(n.id) + '">' + esc(n.name) + ' <small>' + n.km + 'km</small></button>';
    }).join(' ') + '</p>';
  }

  function trekCard(e) {
    return '<div class="spot-body">'
      + '<div class="spot-k">' + esc(e.region) + ' · 트레킹 코스</div>'
      + '<h3 class="spot-name">' + esc(e.name) + '<span class="spot-badges"><span class="tk-tag tk-tag--' + ({ '쉬움': 'easy', '보통': 'mid', '어려움': 'hard' }[e.difficulty] || 'mid') + '">' + esc(e.difficulty) + '</span></span></h3>'
      + '<div class="spot-area">' + esc(e.area) + '</div>'
      + '<dl class="spot-dl">'
      + '<dt>거리</dt><dd>' + e.distance_km + 'km</dd>'
      + '<dt>시간</dt><dd>' + esc(e.duration) + '</dd>'
      + '<dt>계절</dt><dd>' + esc(e.season) + '</dd>'
      + '<dt>특징</dt><dd>' + esc(e.highlight) + '</dd>'
      + '</dl>'
      + nearHtml(e)
      + '<div class="spot-acts">'
      + '<a class="linkout linkout--main linkout--book" href="' + esc(e.official_url) + '" target="_blank" rel="noopener">공식 안내 ↗</a>'
      + '<a class="linkout" href="' + kakaoTo(e) + '" target="_blank" rel="noopener">카카오맵 길찾기 ↗</a>'
      + '<a class="linkout" href="' + kakaoMap(e) + '" target="_blank" rel="noopener">카카오맵에서 보기 ↗</a>'
      + '</div>'
      + (e.official_label ? '<p class="spot-cap">' + esc(e.official_label) + '</p>' : '')
      + '</div>';
  }

  function campCard(e) {
    var oc = OWN_CLS[e.ownership] || 'pub';
    return '<div class="spot-body">'
      + '<div class="spot-k">' + esc(e.region) + ' · 캠핑지</div>'
      + '<h3 class="spot-name">' + esc(e.name) + '<span class="spot-badges"><span class="cp-own cp-own--' + oc + '">' + esc(e.ownership) + '</span></span></h3>'
      + '<div class="spot-area">' + esc(e.area) + '</div>'
      + '<dl class="spot-dl">'
      + '<dt>구분</dt><dd>' + esc(e.ownership) + ' 캠핑지</dd>'
      + '<dt>유형</dt><dd>' + esc(e.camp_type) + '</dd>'
      + '<dt>특징</dt><dd>' + esc(e.highlight) + '</dd>'
      + '<dt>예약처</dt><dd>' + esc(e.booking_info) + '</dd>'
      + '</dl>'
      + nearHtml(e)
      + '<div class="spot-acts">'
      + '<a class="linkout linkout--main linkout--book" href="' + esc(e.official_url) + '" target="_blank" rel="noopener">공식·예약 페이지 ↗</a>'
      + '<a class="linkout" href="' + kakaoTo(e) + '" target="_blank" rel="noopener">카카오맵 길찾기 ↗</a>'
      + '<a class="linkout" href="' + kakaoMap(e) + '" target="_blank" rel="noopener">카카오맵에서 보기 ↗</a>'
      + '</div>'
      + (e.official_label ? '<p class="spot-cap">' + esc(e.official_label) + '</p>' : '')
      + '</div>';
  }

  /* ---------------- Korea render ---------------- */
  function renderKorea() {
    var g = kSpots();
    var pts = g.main.concat(g.metro);
    var listEntries = pts.map(function (pt) { return pt.e; }).concat(g.rest);
    if (!listEntries.some(function (e) { return e.id === state.sel; })) {
      state.sel = listEntries.length ? listEntries[0].id : null;
    }
    var pinsEl = $('#kpins');
    pinsEl.innerHTML = g.main.map(function (pt) { return pinHTML(pt.e, pt.x, pt.y, pt.x > 250); }).join('')
      + (g.metro.length ? '<g class="cluster" aria-hidden="true"><circle cx="130.6" cy="78.4" r="5"/><text x="123" y="70.5" text-anchor="end">수도권 ' + g.metro.length + '</text></g>' : '');
    var seoulEl = $('#kseoulpins');
    if (seoulEl) seoulEl.innerHTML = g.metro.map(function (pt) { return pinHTML(pt.e, pt.x, pt.y, pt.x > 112); }).join('');
    var ins = $('#insetKr');
    if (ins) ins.hidden = (g.metro.length === 0);
    var kmap = $('#kmap');
    if (kmap) kmap.setAttribute('aria-label', '대한민국 사우나·온천·트레킹·캠핑 지도 — ' + (GROUP_LABEL[state.kf] || '전체') + ' ' + pts.length + '곳');

    var sel = listEntries.filter(function (e) { return e.id === state.sel; })[0] || null;
    if (sel) {
      $('#spotCard').innerHTML = sel.type === 'spring' ? springCard(sel) : sel.type === 'trek' ? trekCard(sel) : sel.type === 'camp' ? campCard(sel) : placeCard(sel);
    } else {
      $('#spotCard').innerHTML = emptyCard();
    }
    renderList(listEntries);
    syncKakao(listEntries, state.sel);
    var title = $('#listTitle');
    if (title) title.innerHTML = '한국' + (state.krRegion !== 'all' ? ' · ' + KR_REGION_NAME[state.krRegion] : '') + ' · ' + (GROUP_LABEL[state.kf] || '전체') + (state.kf === 'camp' && state.camp !== '전체' ? ' · ' + esc(state.camp) : '') + (state.bookOnly ? ' · 예약 가능' : '') + (state.q ? ' · “' + esc(state.q) + '”' : '') + ' <span>' + listEntries.length + '곳</span>';
    setStatus('한국', listEntries.length);
    var note = $('#mapNote');
    if (note) {
      if (state.q) {
        note.textContent = '“' + state.q + '” 검색 결과 ' + listEntries.length + '곳을 표시하고 있습니다. 검색어를 지우면 전체 목록으로 돌아갑니다.';
      } else if (kakaoReady()) {
        note.textContent = '카카오맵 지도입니다. 핀을 누르면 시설 설명이 열리고, 목록에서 고르면 해당 위치로 이동합니다.'
          + (g.rest.length ? ' 좌표가 공개되지 않은 ' + g.rest.length + '곳은 핀 없이 아래 목록에서만 소개합니다.' : '');
      } else {
        note.textContent = '핀은 시설 소재지의 대략적 위치이며, 가까운 곳은 조금씩 어긋나게 찍었습니다. 핀을 누르면 설명과 카카오맵 길찾기가 열립니다.'
          + (g.rest.length ? ' 좌표가 공개되지 않은 ' + g.rest.length + '곳은 핀 대신 아래 목록에서만 소개합니다.' : '');
      }
    }
  }

  function emptyCard() {
    return '<div class="spot-empty-card">'
      + '<div class="spot-empty-k">NO RESULTS · 0</div>'
      + '<p class="spot-empty-t">조건에 맞는 시설이 없습니다.</p>'
      + '<p class="spot-empty-d">' + (state.q ? '검색어 “' + esc(state.q) + '”에 맞는 곳을 찾지 못했습니다. 다른 낱말로 찾거나 지역·분류를 바꿔 보세요.' : '이 분류에는 등록된 곳이 없습니다. 분류를 바꿔 보세요.') + '</p>'
      + (state.q ? '<button type="button" class="linkout linkout--main" data-clear-search>검색어 지우기</button>' : '')
      + '</div>';
  }

  function setStatus(regionName, n) {
    var el = $('#mapResultStatus');
    if (el) el.textContent = regionName + ' 검색 결과 ' + n + '곳' + (state.q ? ' · “' + state.q + '”' : '');
  }

  function renderList(entries) {
    var list = $('#spotList');
    if (!list) return;
    if (!entries.length) {
      list.innerHTML = '<div class="spot-empty">조건에 맞는 시설이 없습니다.'
        + (state.q ? ' <button type="button" class="spot-empty-clear" data-clear-search>검색어 지우기</button>' : '')
        + '</div>';
      return;
    }
    list.innerHTML = entries.map(function (e, i) {
      var sub = e.type === 'spring' ? '온천 · ' + e.region
        : e.type === 'trek' ? '트레킹 · ' + e.region
        : e.type === 'camp' ? '캠핑 ' + e.ownership + ' · ' + e.region
        : (KIND_LABEL[e.kind] || '') + ' · ' + e.region;
      var bk = hasBooking(e) && e.type !== 'trek' && e.type !== 'camp' ? '<span class="bk-tag" title="예약 가능">예약</span>' : '';
      if (e.type === 'camp') bk = '<span class="cp-own cp-own--' + (OWN_CLS[e.ownership] || 'pub') + '">' + esc(e.ownership) + '</span>';
      return '<button type="button" class="spot-item' + (e.id === state.sel ? ' is-on' : '') + '" data-id="' + esc(e.id) + '">'
        + '<span class="no">' + pad(i + 1) + '</span>'
        + '<span class="nm">' + esc(e.name) + bk + badgesHTML(e) + '</span>'
        + '<span class="rg">' + esc(sub) + '</span></button>';
    }).join('');
    var cur = list.querySelector('.is-on');
    if (cur && cur.scrollIntoView) {
      try { cur.scrollIntoView({ block: 'nearest' }); } catch (err) {}
    }
  }

  /* ---------------- overseas ---------------- */
  function ovSpots(cc) {
    var M = D.overseasMaps[cc], I = M.inset;
    var pts = [], ins = [], all = [];
    D.overseas.filter(function (o) {
      return o.country === cc && (cc !== 'jp' || state.jp === 'all' || o.kind === state.jp)
        && matchesQ(o) && (!state.bookOnly || hasBooking(o));
    }).forEach(function (o) {
      var t = { kind: o.kind, id: o.id, name: o.name, region: o.region, area: o.area, lat: o.lat, lng: o.lng, ref: o, type: 'overseas' };
      if (I && o.lat >= I.minlat && o.lat <= I.maxlat && o.lng >= I.minlon && o.lng <= I.maxlon) {
        t.x = I.pad + (o.lng - I.minlon) * I.coslat * I.scale;
        t.y = I.pad + (I.maxlat - o.lat) * I.scale;
        ins.push(t);
      } else {
        t.x = M.pad + (o.lng - M.minlon) * M.coslat * M.scale;
        t.y = M.pad + (M.maxlat - o.lat) * M.scale;
        pts.push(t);
      }
      all.push(t);
    });
    spread(pts, 14);
    if (ins.length) spread(ins, 12.5);
    return { M: M, pts: pts, inset: ins, all: all };
  }

  function renderOverseas() {
    var cc = state.region;
    var g = ovSpots(cc);
    var M = g.M, I = M.inset;
    var svg = $('#omap');
    svg.setAttribute('viewBox', '0 0 ' + M.width + ' ' + M.height);
    svg.setAttribute('aria-label', CCNAME[cc] + ' 온천·사우나 지도 — ' + g.all.length + '곳');
    $('#oland').innerHTML = M.paths.map(function (d) { return '<path class="land" d="' + d + '"/>'; }).join('');

    var cl = '';
    if (I && g.inset.length) {
      var x0 = M.pad + (I.minlon - M.minlon) * M.coslat * M.scale;
      var x1 = M.pad + (I.maxlon - M.minlon) * M.coslat * M.scale;
      var y0 = M.pad + (M.maxlat - I.maxlat) * M.scale;
      var y1 = M.pad + (M.maxlat - I.minlat) * M.scale;
      cl = '<rect class="jbox" x="' + x0.toFixed(1) + '" y="' + y0.toFixed(1) + '" width="' + (x1 - x0).toFixed(1) + '" height="' + (y1 - y0).toFixed(1) + '" rx="1.6"/>'
        + '<text class="jbox-label" x="' + (x1 + 10).toFixed(1) + '" y="' + ((y0 + y1) / 2 + 2.1).toFixed(1) + '">' + esc(I.short) + ' ' + g.inset.length + ' →</text>';
    }
    $('#ocluster').innerHTML = cl;

    if (!g.all.some(function (pt) { return pt.id === state.sel; })) {
      state.sel = g.all.length ? g.all[0].id : null;
    }
    $('#opins').innerHTML = g.pts.map(function (pt) { return pinHTML(pt, pt.x, pt.y, pt.x > M.width - 96); }).join('');

    var ji = $('#insetOv'), jm = $('#osvg-in');
    if (ji && jm) {
      if (I && g.inset.length) {
        var labs = (I.labels || []).map(function (l) {
          return '<text class="inset-city" x="' + l.x + '" y="' + l.y + '" text-anchor="middle">' + esc(l.t) + '</text>';
        }).join('');
        jm.setAttribute('viewBox', '0 0 ' + I.width + ' ' + I.height);
        jm.setAttribute('aria-label', CCNAME[cc] + ' 확대도(' + I.cap + ')');
        jm.innerHTML = '<rect class="inset-bg" x="0" y="0" width="' + I.width + '" height="' + I.height + '" rx="2"/>' + labs
          + '<text class="inset-sea" x="' + (I.width - 6) + '" y="' + (I.height - 5) + '" text-anchor="end">' + esc(I.corner || '') + '</text>'
          + '<g id="opinsInset">' + g.inset.map(function (pt) { return pinHTML(pt, pt.x, pt.y, pt.x > I.width * 0.62); }).join('') + '</g>';
        var cap = ji.querySelector('.inset-cap');
        if (cap) cap.textContent = I.cap + ' ' + g.inset.length + '곳';
        ji.hidden = false;
      } else {
        ji.hidden = true;
      }
    }

    var sel = null;
    g.all.forEach(function (pt) { if (pt.id === state.sel) sel = pt.ref; });
    if (sel) $('#spotCard').innerHTML = overseasCard(sel);
    else $('#spotCard').innerHTML = emptyCard();
    renderList(g.all.map(function (pt) { return pt.ref; }).map(function (p) {
      var e = {}; for (var k in p) e[k] = p[k];
      e.type = 'overseas'; e.kind = p.kind; return e;
    }));
    var title = $('#listTitle');
    if (title) {
      var sub = cc === 'jp' && state.jp !== 'all' ? ' · ' + (OV_KIND[state.jp] || '') : '';
      title.innerHTML = CCNAME[cc] + sub + (state.bookOnly ? ' · 예약 가능' : '') + (state.q ? ' · “' + esc(state.q) + '”' : '') + ' <span>' + g.all.length + '곳</span>';
    }
    setStatus(CCNAME[cc], g.all.length);
    updateGmap(cc, sel);
    var note = $('#mapNote');
    if (note) {
      if (state.q) {
        note.textContent = '“' + state.q + '” 검색 결과 ' + g.all.length + '곳을 표시하고 있습니다. 검색어를 지우면 전체 목록으로 돌아갑니다.';
      } else if (gmapState.dead) {
        note.textContent = CCNAME[cc] + ' 지도 · 핀은 시설의 대략적 위치이며, 가까운 곳은 조금씩 어긋나게 찍었습니다. 핀을 누르면 설명과 구글맵 길찾기가 열립니다.';
      } else {
        note.textContent = CCNAME[cc] + ' 구글맵입니다. 목록에서 시설을 고르면 그 시설 위치로 지도가 바뀌고, ‘지역 전체 보기’로 나라 전체를 볼 수 있습니다.';
      }
    }
  }

  /* ---------------- switching ---------------- */
  function setRegion(r) {
    state.region = r;
    $$('#regionTabs .rtab').forEach(function (b) {
      var on = b.getAttribute('data-region') === r;
      b.classList.toggle('is-on', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    var kr = r === 'kr';
    $('#kmapWrap').hidden = !kr;
    $('#ovMapWrap').hidden = kr;
    $('#insetKr').hidden = kr ? $('#insetKr').hidden : true;
    if (kr) { $('#insetOv').hidden = true; }
    $('#kFilters').hidden = !kr;
    var picker = $('#krRegionPicker'); if (picker) picker.hidden = !kr;
    $('#jpFilters').hidden = r !== 'jp';
    $('#legendKr').hidden = !kr;
    $('#legendOv').hidden = kr;
    $('#kNoteLegend') && ($('#kNoteLegend').hidden = !kr);
    state.sel = null;
    state.garea = false;
    if (kr) { state.kf = 'all'; state.camp = '전체'; state.jp = 'all'; state.krRegion = 'all'; syncChips(); syncKrPicker(); renderKorea(); activateKakao(); if (kakaoReady()) fitKakao(); }
    else {
      if (r === 'jp') state.jp = 'all';
      syncChips();
      renderOverseas();
      $('#insetKr').hidden = true;
    }
  }

  function syncChips() {
    $$('#kFilters .chip').forEach(function (c) { c.classList.toggle('is-on', c.getAttribute('data-kf') === state.kf); });
    $$('#jpFilters .chip').forEach(function (c) { c.classList.toggle('is-on', c.getAttribute('data-jp') === state.jp); });
    $$('#campFilters .chip').forEach(function (c) { c.classList.toggle('is-on', c.getAttribute('data-camp') === state.camp); });
    var cf = $('#campFilters'); if (cf) cf.hidden = !(state.region === 'kr' && state.kf === 'camp');
    syncBookOnly();
  }

  function syncBookOnly() {
    var b = $('#bookOnly');
    if (!b) return;
    b.classList.toggle('is-on', state.bookOnly);
    b.setAttribute('aria-pressed', state.bookOnly ? 'true' : 'false');
    var mark = b.querySelector('.bf-mark');
    if (mark) mark.textContent = state.bookOnly ? '●' : '○';
  }

  function select(id, opts) {
    opts = opts || {};
    state.sel = id;
    if (state.region === 'kr') {
      renderKorea();
      if (opts.pan) panKakaoTo(id, !!opts.zoom);
    } else {
      state.garea = false;
      renderOverseas();
    }
  }

  function goTo(id, opts) {
    opts = opts || {};
    clearSearch(false);
    state.bookOnly = false;
    var k = KALL.filter(function (e) { return e.id === id; })[0];
    if (k) {
      state.kf = 'all'; state.camp = '전체'; state.krRegion = 'all'; state.region = 'kr'; syncKrPicker();
      // 탭·칩 UI 갱신을 위해 applyRegionUI 를 거치되 선택은 유지
      applyRegionUI('kr');
      state.sel = id; syncChips(); renderKorea();
      panKakaoTo(id, true);
    } else {
      var o = D.overseas.filter(function (x) { return x.id === id; })[0];
      if (!o) return;
      state.jp = 'all';
      state.garea = false;
      applyRegionUI(o.country);
      state.sel = id; syncChips(); renderOverseas();
    }
    if (opts.scroll !== false) {
      var shell = $('.map-shell');
      if (shell) shell.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }

  function applyRegionUI(r) {
    state.region = r;
    $$('#regionTabs .rtab').forEach(function (b) {
      var on = b.getAttribute('data-region') === r;
      b.classList.toggle('is-on', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    var kr = r === 'kr';
    $('#kmapWrap').hidden = !kr;
    $('#ovMapWrap').hidden = kr;
    $('#kFilters').hidden = !kr;
    var picker2 = $('#krRegionPicker'); if (picker2) picker2.hidden = !kr;
    var cf2 = $('#campFilters'); if (cf2) cf2.hidden = !(kr && state.kf === 'camp');
    $('#jpFilters').hidden = r !== 'jp';
    $('#legendKr').hidden = !kr;
    $('#legendOv').hidden = kr;
    if (kr) {
      $('#insetOv').hidden = true;
      activateKakao();
    }
  }

  /* ---------------- search controls ---------------- */
  var searchInput = $('#mapSearch');
  var searchClear = $('#mapSearchClear');
  function clearSearch(refocus) {
    if (searchInput) searchInput.value = '';
    state.q = '';
    if (searchClear) searchClear.hidden = true;
    if (refocus && searchInput) searchInput.focus();
  }
  function rerender() {
    if (state.region === 'kr') {
      renderKorea();
      if (kakaoReady()) fitKakao();
    } else {
      renderOverseas();
    }
  }
  function applySearch() {
    state.q = norm(searchInput ? searchInput.value : '');
    if (searchClear) searchClear.hidden = !(searchInput && searchInput.value.length);
    state.sel = null;
    rerender();
  }
  if (searchInput) {
    searchInput.addEventListener('input', applySearch);
    searchInput.addEventListener('search', applySearch);
    searchInput.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && searchInput.value) {
        e.preventDefault();
        clearSearch(true);
        state.sel = null;
        rerender();
      }
    });
  }
  if (searchClear) searchClear.addEventListener('click', function () {
    clearSearch(true);
    state.sel = null;
    rerender();
  });

  /* ---------------- events ---------------- */
  var tabs = $('#regionTabs');
  if (tabs) tabs.addEventListener('click', function (e) {
    var b = e.target.closest('.rtab');
    if (b) setRegion(b.getAttribute('data-region'));
  });
  var kf = $('#kFilters');
  if (kf) kf.addEventListener('click', function (e) {
    var b = e.target.closest('.chip');
    if (!b) return;
    state.kf = b.getAttribute('data-kf');
    state.camp = '전체';
    state.sel = null;
    syncChips(); renderKorea();
    if (kakaoReady()) fitKakao();
  });
  var cfEl = $('#campFilters');
  if (cfEl) cfEl.addEventListener('click', function (e) {
    var b = e.target.closest('.chip');
    if (!b) return;
    state.camp = b.getAttribute('data-camp');
    state.sel = null;
    syncChips(); renderKorea();
    if (kakaoReady()) fitKakao();
  });
  var jf = $('#jpFilters');
  if (jf) jf.addEventListener('click', function (e) {
    var b = e.target.closest('.chip');
    if (!b) return;
    state.jp = b.getAttribute('data-jp');
    state.sel = null;
    syncChips(); renderOverseas();
  });
  var bookBtn = $('#bookOnly');
  if (bookBtn) bookBtn.addEventListener('click', function () {
    state.bookOnly = !state.bookOnly;
    state.sel = null;
    syncBookOnly();
    rerender();
  });
  var listEl = $('#spotList');
  if (listEl) listEl.addEventListener('click', function (e) {
    var b = e.target.closest('[data-id]');
    if (b) select(b.getAttribute('data-id'), { pan: true, zoom: true });
  });
  function pinClick(container) {
    if (!container) return;
    container.addEventListener('click', function (e) {
      var g = e.target.closest('[data-id]');
      if (g) select(g.getAttribute('data-id'));
    });
    container.addEventListener('keydown', function (e) {
      if (e.key !== 'Enter' && e.key !== ' ') return;
      var g = e.target.closest('[data-id]');
      if (g) { e.preventDefault(); select(g.getAttribute('data-id')); }
    });
  }
  pinClick($('#kmap'));
  pinClick($('#kseoul'));
  pinClick($('#omap'));
  pinClick($('#osvg-in'));

  document.addEventListener('click', function (e) {
    var b = e.target.closest('[data-goto]');
    if (b) { e.preventDefault(); goTo(b.getAttribute('data-goto')); return; }
    var c = e.target.closest('[data-clear-search]');
    if (c) { clearSearch(true); state.sel = null; rerender(); }
  });

  /* ---------------- live map controls ---------------- */
  var kakaoEl = $('#kakaoMap');
  if (kakaoEl) kakaoEl.addEventListener('click', function (e) {
    var b = e.target.closest ? e.target.closest('[data-kpin]') : null;
    if (b) select(b.getAttribute('data-kpin'));
  });
  var zoomInBtn = $('#kmapZoomIn');
  if (zoomInBtn) zoomInBtn.addEventListener('click', function () {
    if (kakaoReady()) kakaoState.map.setLevel(Math.max(1, kakaoState.map.getLevel() - 1), { animate: true });
  });
  var zoomOutBtn = $('#kmapZoomOut');
  if (zoomOutBtn) zoomOutBtn.addEventListener('click', function () {
    if (kakaoReady()) kakaoState.map.setLevel(kakaoState.map.getLevel() + 1, { animate: true });
  });
  var fitBtn = $('#kmapFit');
  if (fitBtn) fitBtn.addEventListener('click', function () { fitKakao(); });
  var gmapPlaceBtn = $('#gmapPlace');
  if (gmapPlaceBtn) gmapPlaceBtn.addEventListener('click', function () {
    if (!state.garea) return;
    state.garea = false;
    renderOverseas();
  });
  var gmapAreaBtn = $('#gmapArea');
  if (gmapAreaBtn) gmapAreaBtn.addEventListener('click', function () {
    if (state.garea) return;
    state.garea = true;
    renderOverseas();
  });

  /* ---------------- Korea region picker ---------------- */
  var krPicker = $('#krRegionPicker');
  function pickKrRegion(slug) {
    state.krRegion = (state.krRegion === slug || slug === 'all') ? 'all' : slug;
    state.sel = null;
    syncKrPicker();
    renderKorea();
    if (kakaoReady()) fitKakao();
  }
  if (krPicker) {
    krPicker.addEventListener('click', function (e) {
      var el = e.target.closest('[data-kr-region]');
      if (el) pickKrRegion(el.getAttribute('data-kr-region'));
    });
    krPicker.addEventListener('keydown', function (e) {
      if (e.key !== 'Enter' && e.key !== ' ') return;
      var el = e.target.closest ? e.target.closest('.kr-tile') : null;
      if (el) { e.preventDefault(); pickKrRegion(el.getAttribute('data-kr-region')); }
    });
  }

  /* ---------------- boot ---------------- */
  var params = new URLSearchParams(location.search);
  var startRegion = params.get('region');
  var startId = params.get('place');
  var startKr = params.get('kr');
  if (startId) {
    goTo(startId, { scroll: false });
  } else if (startKr && KR_REGION_NAME[startKr]) {
    setRegion('kr');
    state.krRegion = startKr; state.sel = null; syncKrPicker(); renderKorea();
    if (kakaoReady()) fitKakao();
  } else if (startRegion && (startRegion === 'kr' || D.overseasMaps[startRegion])) {
    setRegion(startRegion);
  } else {
    setRegion('kr');
  }
  if (location.hash && location.hash.indexOf('#place-') === 0) {
    goTo(decodeURIComponent(location.hash.slice(7)), { scroll: false });
  }
})();
