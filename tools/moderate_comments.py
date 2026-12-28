#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""뢰일리 클럽 댓글 자동 검열·삭제 모듈.

GitHub Actions(`.github/workflows/moderate-comments.yml`)에서
`discussion_comment`(created · edited) 이벤트가 발생할 때 실행되어,
성적 표현·음란/퇴폐·불법 홍보·광고/스팸 댓글을 검사하고
GitHub GraphQL `deleteDiscussionComment` 뮤테이션으로 자동 삭제한다.

브라우저 1차 필터(`assets/js/comments.js`)와 같은 규칙을 쓴다.
두 구현의 규칙성 검증은 `tools/test_moderate_comments.py`와
브라우저 검증 스크립트에서 같은 테스트 벡터로 확인한다.

사용 예:
    python3 tools/moderate_comments.py --text "카톡 주세요 abc123"
    python3 tools/moderate_comments.py --text "라야포르티 다녀왔어요"
    python3 tools/moderate_comments.py --event /path/to/event.json --apply
    GITHUB_TOKEN=... python3 tools/moderate_comments.py --event - --apply
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
import urllib.error
import urllib.request

MAX_LEN = 1500

# (code, label, user-facing message, regex pattern)
# 패턴은 Python re 와 JavaScript RegExp 모두에서 동작하도록 작성한다.
# 공통 플래그: IGNORECASE. (?i) 는 JS에서 쓸 수 없으므로 쓰지 않는다.
RULES = [
    (
        "sexual_ko",
        "성적 표현 · 음란/퇴폐",
        "성적 표현이나 음란·퇴폐성 문구는 게시할 수 없습니다.",
        r"(?:섹스|섹ㅅ|야한|야동|야짤|야사|포르노|음란|퇴폐|성매매|성매수|매춘|조건만남|원조교제|몸캠|"
        r"키스방|휴게텔|룸싸롱|룸살롱|출장\s*(?:안마|마사지|오피|아가씨)|성인\s*(?:사이트|용품|영상|방송|만화)|"
        r"자위(?!대)|오르가즘|애무|펠라치오|사까시|딥페이크|딥페|오피(?!스))",
    ),
    (
        "sexual_en",
        "성적 표현 (English)",
        "Sexual or explicit content is not allowed.",
        r"\b(?:porn|porno|pornography|xxx|hentai|blowjob|handjob|cumshot|creampie|orgasm|masturbat\w*|"
        r"escort|onlyfans|fansly|camgirl|milf|bdsm|fetish|sex|sexy|sexting|nudes?|hookup)\b",
    ),
    (
        "adult_drug",
        "불법 의약품 · 성기능 광고",
        "불법 의약품이나 성기능 광고는 게시할 수 없습니다.",
        r"\b(?:viagra|cialis|kamagra|levitra|tadalafil|sildenafil)\b",
    ),
    (
        "spam_contact",
        "카톡 · 텔레그램 등 연락 유도",
        "카카오톡·텔레그램·오픈채팅 등으로 연락을 유도하는 광고성 댓글은 게시할 수 없습니다.",
        r"(?:카카오톡|카톡|텔레그램|오픈채팅|오픈톡|위챗|왓츠앱|kakaotalk|kakao\s*talk|telegram|openchat|open\s*chat|"
        r"wechat|whatsapp)[^\n]{0,24}(?:아이디|\bid\b|@[a-z0-9_]{3,}|추가|문의|주세요|남겨|연락|검색|초대|디엠|\bdm\b|쪽지|방\s*들어|링크|join|click)",
    ),
    (
        "spam_link",
        "광고 · 스팸 링크(URL)",
        "광고·스팸성 인터넷 주소(URL)는 게시할 수 없습니다.",
        r"(?:https?://|www\.|(?:bit\.ly|tinyurl\.com|t\.co|goo\.gl|linktr\.ee|open\.kakao\.com|t\.me|wa\.me)/?|"
        r"[a-z0-9-]+\.(?:com|net|org|kr|io|xyz|top|shop|info|biz|club|me|link|ly|app|site|online)(?:[/\s]|$))",
    ),
    (
        "spam_phone",
        "전화번호 도배",
        "전화번호 등 연락처를 남기는 광고성 댓글은 게시할 수 없습니다.",
        r"(?:^|[^0-9])01[016789][-.\s]?\d{3,4}[-.\s]?\d{4}|"
        r"(?:^|[^0-9])0(?:2|3[1-3]|4[1-4]|5[1-5]|6[1-4])[-.\s]?\d{3,4}[-.\s]?\d{4}|"
        r"(?:^|[^0-9])\d{3}[-.\s]\d{4}[-.\s]\d{4}",
    ),
    (
        "spam_ad",
        "대출 · 도박 · 코인 등 불법 광고",
        "대출·도박·코인 등 불법 광고성 문구는 게시할 수 없습니다.",
        r"(?:대출|급전|소액결제|현금화|카드깡|작업대출|리딩방|신용불량|신불자|무직자\s*(?:대출|환영)|당일대출|무담보|"
        r"고액알바|단기알바|일당\s*\d+|토토|바카라|카지노\s*(?:사이트|추천|토토)|먹튀|꽁머니|가입코드|"
        r"도박\s*(?:사이트|추천|장)|슬롯\s*사이트|홀덤|에어드랍|에어드롭|프리세일|사전\s*판매|"
        r"리딩\s*(?:방|서비스)|펌프\s*(?:방|진행)|신규\s*코인|비상장\s*코인)",
    ),
    (
        "spam_ad_en",
        "불법 광고 (English)",
        "Advertising or promotional spam is not allowed.",
        r"\b(?:online\s+casino|casino\s+(?:site|online)|betting\s+site|sportsbook|baccarat|poker\s+online|"
        r"gambling\s+site|loan\s+offer|quick\s+loan|crypto\s+pump|pump\s+group|signal\s+group|airdrop)\b",
    ),
    (
        "spam_repeat",
        "도배 · 반복 문자",
        "같은 문자·문구를 반복하는 도배성 댓글은 게시할 수 없습니다.",
        r"(?![ㅋㅎ])(.)\1{14,}|([a-z0-9가-힣]{2,})(?:[ \t,.]+\2){4,}",
    ),
]

_ZERO_WIDTH = re.compile(r"[\u200b-\u200f\ufeff]")
_COMPILED = [(code, label, msg, re.compile(pat, re.IGNORECASE)) for code, label, msg, pat in RULES]


def _prep(text: str) -> tuple[str, str]:
    """NFKC 정규화 + 제로폭 문자 제거. (원문, 공백 제거본)을 돌려준다."""
    s = "" if text is None else str(text)
    try:
        s = unicodedata.normalize("NFKC", s)
    except Exception:
        pass
    s = _ZERO_WIDTH.sub("", s)
    compact = re.sub(r"\s+", "", s)
    return s, compact


def check_comment(text: str) -> dict:
    """댓글을 검사한다.

    반환: {"ok": bool, "blocked": bool, "violations": [{"code","label","message"}], "first": ...}
    """
    norm, compact = _prep(text)
    stripped = norm.strip()
    violations: list[dict] = []

    if not stripped:
        violations.append({"code": "empty", "label": "빈 댓글", "message": "댓글 내용을 입력해 주세요."})
    elif len(norm) > MAX_LEN:
        violations.append({
            "code": "too_long",
            "label": "글자 수 초과",
            "message": f"댓글은 {MAX_LEN}자를 넘을 수 없습니다.",
        })

    if stripped:
        for code, label, message, rx in _COMPILED:
            if rx.search(norm) or rx.search(compact):
                violations.append({"code": code, "label": label, "message": message})

    return {
        "ok": len(violations) == 0,
        "blocked": len(violations) > 0,
        "violations": violations,
        "first": violations[0] if violations else None,
    }


def is_blocked(text: str) -> bool:
    return bool(check_comment(text)["blocked"])


# ------------------------------------------------------------------ GitHub event 처리
SKIP_ASSOCIATIONS = {"OWNER", "MEMBER", "COLLABORATOR"}
SKIP_LOGINS = {"github-actions[bot]", "github-actions", "dependabot[bot]"}


def _graphql(token: str, query: str, variables: dict) -> dict:
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode("utf-8"),
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "loyly-club-comment-moderator",
            "Accept": "application/vnd.github+json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:  # pragma: no cover - network
        body = e.read().decode("utf-8", "replace")
        raise RuntimeError(f"GitHub GraphQL HTTP {e.code}: {body[:400]}") from e
    if data.get("errors"):
        raise RuntimeError("GitHub GraphQL error: " + json.dumps(data["errors"], ensure_ascii=False)[:400])
    return data.get("data") or {}


DELETE_MUTATION = """
mutation ($id: ID!) {
  deleteDiscussionComment(input: {commentId: $id}) {
    comment { id }
  }
}
"""


def delete_comment(token: str, node_id: str) -> dict:
    return _graphql(token, DELETE_MUTATION, {"id": node_id})


def process_event(event: dict, *, apply: bool = False, token: str | None = None) -> dict:
    """discussion_comment 이벤트 하나를 처리한다.

    apply=False 이면 판정만 하고 GitHub API를 호출하지 않는다(dry-run).
    """
    action = (event.get("action") or "").lower()
    out = {"action": action, "decision": "skipped", "deleted": False}

    if action not in ("created", "edited"):
        out["reason"] = f"ignored action: {action or 'unknown'}"
        return out

    comment = event.get("comment") or {}
    body = comment.get("body") or ""
    user = comment.get("user") or {}
    login = (user.get("login") or "").lower()
    assoc = (comment.get("author_association") or "").upper()
    node_id = comment.get("node_id") or ""

    out["author"] = login
    out["association"] = assoc
    out["comment_node_id"] = node_id

    if login in SKIP_LOGINS or assoc in SKIP_ASSOCIATIONS:
        out["reason"] = "trusted author (owner/member/collaborator/bot) skipped"
        return out

    result = check_comment(body)
    out["moderation"] = result
    if result["ok"]:
        out["decision"] = "allowed"
        return out

    out["decision"] = "blocked"
    out["reason"] = result["first"]["message"] if result["first"] else "blocked"

    if not apply:
        out["deleted"] = False
        out["dry_run"] = True
        return out

    if not node_id:
        out["error"] = "comment.node_id missing in event payload"
        return out
    tok = token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not tok:
        out["error"] = "GITHUB_TOKEN not set"
        return out
    try:
        delete_comment(tok, node_id)
        out["deleted"] = True
        out["decision"] = "deleted"
    except Exception as e:  # pragma: no cover - network
        out["error"] = str(e)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="뢰일리 클럽 댓글 자동 검열·삭제")
    ap.add_argument("--event", help="GitHub event JSON 파일 경로(또는 '-')")
    ap.add_argument("--text", help="댓글 텍스트만 검사")
    ap.add_argument("--apply", action="store_true", help="차단 판정 시 GitHub GraphQL로 실제 삭제")
    ap.add_argument("--json", action="store_true", help="결과를 JSON으로 출력")
    args = ap.parse_args(argv)

    if args.text is not None:
        res = check_comment(args.text)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            if res["ok"]:
                print("ALLOWED")
            else:
                print("BLOCKED: " + " / ".join(f"{v['code']}: {v['label']}" for v in res["violations"]))
        return 0

    event_path = args.event or os.environ.get("GITHUB_EVENT_PATH")
    if not event_path:
        print("--event 또는 --text 가 필요합니다.", file=sys.stderr)
        return 2
    if event_path == "-":
        event = json.load(sys.stdin)
    else:
        with open(event_path, encoding="utf-8") as f:
            event = json.load(f)

    res = process_event(event, apply=args.apply)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(res, ensure_ascii=False))
    if res.get("error"):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
