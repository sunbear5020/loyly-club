/* 뢰일리 클럽 댓글 — 1차 자동 검열 + GitHub Discussions(giscus) 연결 + 브라우저 미리보기
   규칙은 tools/moderate_comments.py (GitHub Actions 자동 삭제)와 같은 목록을 쓴다. */
(function (root) {
  'use strict';

  var MAX_LEN = 1500;

  var RULE_DEFS = [
    {
      code: 'sexual_ko',
      label: '성적 표현 · 음란/퇴폐',
      message: '성적 표현이나 음란·퇴폐성 문구는 게시할 수 없습니다.',
      pattern: '(?:섹스|섹ㅅ|야한|야동|야짤|야사|포르노|음란|퇴폐|성매매|성매수|매춘|조건만남|원조교제|몸캠|' +
        '키스방|휴게텔|룸싸롱|룸살롱|출장\\s*(?:안마|마사지|오피|아가씨)|성인\\s*(?:사이트|용품|영상|방송|만화)|' +
        '자위(?!대)|오르가즘|애무|펠라치오|사까시|딥페이크|딥페|오피(?!스))'
    },
    {
      code: 'sexual_en',
      label: '성적 표현 (English)',
      message: 'Sexual or explicit content is not allowed.',
      pattern: '\\b(?:porn|porno|pornography|xxx|hentai|blowjob|handjob|cumshot|creampie|orgasm|masturbat\\w*|' +
        'escort|onlyfans|fansly|camgirl|milf|bdsm|fetish|sex|sexy|sexting|nudes?|hookup)\\b'
    },
    {
      code: 'adult_drug',
      label: '불법 의약품 · 성기능 광고',
      message: '불법 의약품이나 성기능 광고는 게시할 수 없습니다.',
      pattern: '\\b(?:viagra|cialis|kamagra|levitra|tadalafil|sildenafil)\\b'
    },
    {
      code: 'spam_contact',
      label: '카톡 · 텔레그램 등 연락 유도',
      message: '카카오톡·텔레그램·오픈채팅 등으로 연락을 유도하는 광고성 댓글은 게시할 수 없습니다.',
      pattern: '(?:카카오톡|카톡|텔레그램|오픈채팅|오픈톡|위챗|왓츠앱|kakaotalk|kakao\\s*talk|telegram|openchat|open\\s*chat|' +
        'wechat|whatsapp)[^\\n]{0,24}(?:아이디|\\bid\\b|@[a-z0-9_]{3,}|추가|문의|주세요|남겨|연락|검색|초대|디엠|\\bdm\\b|쪽지|방\\s*들어|링크|join|click)'
    },
    {
      code: 'spam_link',
      label: '광고 · 스팸 링크(URL)',
      message: '광고·스팸성 인터넷 주소(URL)는 게시할 수 없습니다.',
      pattern: '(?:https?://|www\\.|(?:bit\\.ly|tinyurl\\.com|t\\.co|goo\\.gl|linktr\\.ee|open\\.kakao\\.com|t\\.me|wa\\.me)/?|' +
        '[a-z0-9-]+\\.(?:com|net|org|kr|io|xyz|top|shop|info|biz|club|me|link|ly|app|site|online)(?:[/\\s]|$))'
    },
    {
      code: 'spam_phone',
      label: '전화번호 도배',
      message: '전화번호 등 연락처를 남기는 광고성 댓글은 게시할 수 없습니다.',
      pattern: '(?:^|[^0-9])01[016789][-.\\s]?\\d{3,4}[-.\\s]?\\d{4}|' +
        '(?:^|[^0-9])0(?:2|3[1-3]|4[1-4]|5[1-5]|6[1-4])[-.\\s]?\\d{3,4}[-.\\s]?\\d{4}|' +
        '(?:^|[^0-9])\\d{3}[-.\\s]\\d{4}[-.\\s]\\d{4}'
    },
    {
      code: 'spam_ad',
      label: '대출 · 도박 · 코인 등 불법 광고',
      message: '대출·도박·코인 등 불법 광고성 문구는 게시할 수 없습니다.',
      pattern: '(?:대출|급전|소액결제|현금화|카드깡|작업대출|리딩방|신용불량|신불자|무직자\\s*(?:대출|환영)|당일대출|무담보|' +
        '고액알바|단기알바|일당\\s*\\d+|토토|바카라|카지노\\s*(?:사이트|추천|토토)|먹튀|꽁머니|가입코드|' +
        '도박\\s*(?:사이트|추천|장)|슬롯\\s*사이트|홀덤|에어드랍|에어드롭|프리세일|사전\\s*판매|' +
        '리딩\\s*(?:방|서비스)|펌프\\s*(?:방|진행)|신규\\s*코인|비상장\\s*코인)'
    },
    {
      code: 'spam_ad_en',
      label: '불법 광고 (English)',
      message: 'Advertising or promotional spam is not allowed.',
      pattern: '\\b(?:online\\s+casino|casino\\s+(?:site|online)|betting\\s+site|sportsbook|baccarat|poker\\s+online|' +
        'gambling\\s+site|loan\\s+offer|quick\\s+loan|crypto\\s+pump|pump\\s+group|signal\\s+group|airdrop)\\b'
    },
    {
      code: 'spam_repeat',
      label: '도배 · 반복 문자',
      message: '같은 문자·문구를 반복하는 도배성 댓글은 게시할 수 없습니다.',
      pattern: '(?![ㅋㅎ])(.)\\1{14,}|([a-z0-9가-힣]{2,})(?:[ \\t,.]+\\2){4,}'
    }
  ];

  var RULES = RULE_DEFS.map(function (r) {
    return { code: r.code, label: r.label, message: r.message, re: new RegExp(r.pattern, 'i') };
  });

  var ZERO_WIDTH = /[\u200b-\u200f\ufeff]/g;
  var WS_ALL = /\s+/g;

  function prep(text) {
    var s = text == null ? '' : String(text);
    if (s.normalize) {
      try { s = s.normalize('NFKC'); } catch (e) {}
    }
    s = s.replace(ZERO_WIDTH, '');
    return { norm: s, compact: s.replace(WS_ALL, '') };
  }

  function checkCommentModeration(text) {
    var p = prep(text);
    var stripped = p.norm.trim();
    var violations = [];
    if (!stripped) {
      violations.push({ code: 'empty', label: '빈 댓글', message: '댓글 내용을 입력해 주세요.' });
    } else if (p.norm.length > MAX_LEN) {
      violations.push({ code: 'too_long', label: '글자 수 초과', message: '댓글은 ' + MAX_LEN + '자를 넘을 수 없습니다.' });
    }
    if (stripped) {
      for (var i = 0; i < RULES.length; i++) {
        var r = RULES[i];
        if (r.re.test(p.norm) || r.re.test(p.compact)) {
          violations.push({ code: r.code, label: r.label, message: r.message });
        }
      }
    }
    return {
      ok: violations.length === 0,
      blocked: violations.length > 0,
      violations: violations,
      first: violations.length ? violations[0] : null
    };
  }

  root.LOYLY_COMMENTS = {
    checkCommentModeration: checkCommentModeration,
    MAX_LEN: MAX_LEN,
    RULES: RULE_DEFS
  };

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = { checkCommentModeration: checkCommentModeration, MAX_LEN: MAX_LEN, RULES: RULE_DEFS };
  }

  if (typeof document === 'undefined') return;

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function storageKey(pageId) { return 'loyly_cmt_v1:' + pageId; }

  function loadDrafts(pageId) {
    try {
      var raw = root.localStorage.getItem(storageKey(pageId));
      var arr = raw ? JSON.parse(raw) : [];
      if (!Array.isArray(arr)) return [];
      // 예전에 저장됐더라도 지금 규칙에 걸리는 댓글은 버린다.
      var kept = arr.filter(function (d) {
        return d && typeof d.body === 'string' && checkCommentModeration(d.body).ok;
      });
      if (kept.length !== arr.length) saveDrafts(pageId, kept);
      return kept;
    } catch (e) { return []; }
  }

  function saveDrafts(pageId, arr) {
    try { root.localStorage.setItem(storageKey(pageId), JSON.stringify(arr)); } catch (e) {}
  }

  function fmtTime(iso) {
    var d = new Date(iso);
    if (isNaN(d.getTime())) return '';
    function z(n) { return (n < 10 ? '0' : '') + n; }
    return d.getFullYear() + '.' + z(d.getMonth() + 1) + '.' + z(d.getDate()) + ' ' + z(d.getHours()) + ':' + z(d.getMinutes());
  }

  function mountGiscus(box, host, notice) {
    var repo = box.getAttribute('data-giscus-repo') || '';
    var repoId = box.getAttribute('data-giscus-repo-id') || '';
    var category = box.getAttribute('data-giscus-category') || '';
    var categoryId = box.getAttribute('data-giscus-category-id') || '';
    var mapping = box.getAttribute('data-giscus-mapping') || 'pathname';
    if (!repo || !repoId || !categoryId) return false;

    if (notice) {
      notice.className = 'cmt-status is-live';
      notice.textContent = '댓글은 GitHub 계정으로 작성됩니다. 성적 표현·음란/퇴폐·광고/스팸 댓글은 자동 검열로 삭제됩니다.';
    }
    var s = document.createElement('script');
    s.src = 'https://giscus.app/client.js';
    s.async = true;
    s.crossOrigin = 'anonymous';
    s.setAttribute('data-repo', repo);
    s.setAttribute('data-repo-id', repoId);
    s.setAttribute('data-category', category || 'Comments');
    s.setAttribute('data-category-id', categoryId);
    s.setAttribute('data-mapping', mapping);
    s.setAttribute('data-strict', '0');
    s.setAttribute('data-reactions-enabled', '1');
    s.setAttribute('data-emit-metadata', '0');
    s.setAttribute('data-input-position', 'top');
    s.setAttribute('data-theme', 'light');
    s.setAttribute('data-lang', 'ko');
    s.setAttribute('data-loading', 'lazy');
    host.hidden = false;
    host.appendChild(s);
    return true;
  }

  function mountFallback(box) {
    var pageId = box.getAttribute('data-page-id') || (location.pathname + location.hash);
    var form = box.querySelector('#cmtForm');
    var bodyEl = box.querySelector('#cmtBody');
    var nameEl = box.querySelector('#cmtName');
    var warnEl = box.querySelector('#cmtWarn');
    var countEl = box.querySelector('#cmtCount');
    var submitEl = box.querySelector('#cmtSubmit');
    var listEl = box.querySelector('#cmtList');
    var emptyEl = box.querySelector('#cmtEmpty');
    var listCountEl = box.querySelector('#cmtListCount');
    if (!form || !bodyEl) return;

    var drafts = loadDrafts(pageId);

    function setWarn(result) {
      if (result.blocked) {
        var msg = result.first ? result.first.message : '게시할 수 없는 표현이 포함되어 있습니다.';
        warnEl.textContent = '자동 검열로 차단되었습니다 — ' + msg;
        warnEl.hidden = false;
        bodyEl.classList.add('is-invalid');
        bodyEl.setAttribute('aria-invalid', 'true');
        if (submitEl) submitEl.disabled = true;
        return true;
      }
      warnEl.hidden = true;
      warnEl.textContent = '';
      bodyEl.classList.remove('is-invalid');
      bodyEl.removeAttribute('aria-invalid');
      if (submitEl) submitEl.disabled = false;
      return false;
    }

    function updateCount() {
      if (countEl) countEl.textContent = bodyEl.value.length + ' / ' + MAX_LEN;
    }

    function renderList() {
      if (!listEl) return;
      if (!drafts.length) {
        listEl.innerHTML = '';
        if (emptyEl) emptyEl.hidden = false;
        if (listCountEl) listCountEl.textContent = '0';
        return;
      }
      if (emptyEl) emptyEl.hidden = true;
      if (listCountEl) listCountEl.textContent = String(drafts.length);
      listEl.innerHTML = drafts.map(function (d) {
        return '<li class="cmt-item" data-cmt-id="' + esc(d.id) + '">' +
          '<div class="cmt-item-head">' +
          '<span class="cmt-item-name">' + esc(d.name || '익명') + '</span>' +
          '<span class="cmt-item-time">' + esc(fmtTime(d.at)) + ' · 미리보기</span>' +
          '<button type="button" class="cmt-item-del" data-cmt-del="' + esc(d.id) + '" aria-label="이 미리보기 댓글 삭제">삭제</button>' +
          '</div>' +
          '<p class="cmt-item-body">' + esc(d.body) + '</p>' +
          '</li>';
      }).join('');
    }

    bodyEl.addEventListener('input', function () {
      updateCount();
      var res = checkCommentModeration(bodyEl.value);
      if (bodyEl.value.trim().length) setWarn(res);
      else {
        warnEl.hidden = true;
        bodyEl.classList.remove('is-invalid');
        bodyEl.removeAttribute('aria-invalid');
        if (submitEl) submitEl.disabled = false;
      }
    });

    form.addEventListener('submit', function (ev) {
      ev.preventDefault();
      var text = bodyEl.value.replace(/\s+$/, '');
      var res = checkCommentModeration(text);
      if (setWarn(res)) {
        bodyEl.focus();
        return;
      }
      var name = (nameEl && nameEl.value ? nameEl.value.trim() : '').slice(0, 24);
      drafts.unshift({
        id: 'c' + Date.now().toString(36) + Math.random().toString(36).slice(2, 7),
        name: name || '익명',
        body: text,
        at: new Date().toISOString()
      });
      drafts = drafts.slice(0, 100);
      saveDrafts(pageId, drafts);
      bodyEl.value = '';
      updateCount();
      setWarn({ blocked: false });
      renderList();
      if (submitEl) submitEl.focus();
    });

    if (listEl) listEl.addEventListener('click', function (ev) {
      var b = ev.target.closest ? ev.target.closest('[data-cmt-del]') : null;
      if (!b) return;
      var id = b.getAttribute('data-cmt-del');
      drafts = drafts.filter(function (d) { return d.id !== id; });
      saveDrafts(pageId, drafts);
      renderList();
    });

    updateCount();
    renderList();
  }

  function initBox(box) {
    var enabled = box.getAttribute('data-giscus-enabled') === '1';
    var notice = box.querySelector('#cmtModeNotice');
    var giscusHost = box.querySelector('#cmtGiscus');
    var fallback = box.querySelector('#cmtFallback');

    if (enabled && giscusHost && mountGiscus(box, giscusHost, notice)) {
      if (fallback) fallback.hidden = true;
      return;
    }
    if (notice) {
      notice.className = 'cmt-status';
      notice.textContent = '댓글 저장소(GitHub Discussions)를 준비 중입니다. 지금은 이 브라우저에만 저장되는 미리보기 댓글로 작성 규칙과 자동 검열을 먼저 시험할 수 있습니다.';
    }
    if (giscusHost) giscusHost.hidden = true;
    if (fallback) fallback.hidden = false;
    mountFallback(box);
  }

  function initAll() {
    var boxes = document.querySelectorAll('[data-comments]');
    Array.prototype.forEach.call(boxes, initBox);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initAll);
  } else {
    initAll();
  }
})(typeof window !== 'undefined' ? window : globalThis);
