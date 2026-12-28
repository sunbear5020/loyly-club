#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""giscus(GitHub Discussions 댓글) 연결 설정 도우미.

전제(각각 1회, 저장소 관리자 권한):
  1. 저장소 Settings → Features → Discussions 를 켠다.
  2. https://github.com/apps/giscus 에서 giscus 앱을 이 저장소에 설치한다.
  3. Discussions 에 'Comments' 카테고리(또는 원하는 이름)가 있는지 확인한다.

그다음 이 스크립트를 실행하면 data/site.json 의 "giscus" 설정에 그대로 넣을
repoId · categoryId 를 출력한다.

    python3 projects/loyly-club-web/tools/setup_giscus.py
    python3 projects/loyly-club-web/tools/setup_giscus.py --category Comments --write

gh CLI 가 로그인되어 있으면 gh api graphql 을 쓰고, 아니면 GITHUB_TOKEN 환경변수를
사용한다.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
SITE_JSON = WEB / "data" / "site.json"
REPO = "sunbear5020/loyly-club"

QUERY = """
query ($owner: String!, $name: String!) {
  repository(owner: $owner, name: $name) {
    id
    hasDiscussionsEnabled
    discussionCategories(first: 25) {
      nodes { id name slug }
    }
  }
}
"""


def gql(query: str, variables: dict) -> dict:
    # 1) gh CLI 우선
    try:
        args = ["gh", "api", "graphql", "-f", f"query={query}"]
        for k, v in variables.items():
            args += ["-F", f"{k}={v}"]
        p = subprocess.run(args, capture_output=True, text=True, timeout=30)
        if p.returncode == 0 and p.stdout.strip():
            return json.loads(p.stdout)
    except Exception:
        pass
    # 2) GITHUB_TOKEN fallback
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        raise RuntimeError("gh CLI 또는 GITHUB_TOKEN 이 필요합니다.")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode("utf-8"),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:300]}") from e


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=REPO)
    ap.add_argument("--category", default="Comments")
    ap.add_argument("--write", action="store_true", help="data/site.json 의 giscus 설정을 갱신하고 enabled=true 로")
    args = ap.parse_args(argv)

    owner, name = args.repo.split("/", 1)
    data = gql(QUERY, {"owner": owner, "name": name})
    if data.get("errors"):
        print("GraphQL error:", json.dumps(data["errors"], ensure_ascii=False), file=sys.stderr)
        return 1
    repo = data["data"]["repository"]
    if not repo.get("hasDiscussionsEnabled"):
        print("Discussions 가 아직 꺼져 있습니다. GitHub 저장소 Settings → Features → Discussions 를 먼저 켜 주세요.")
        print("그리고 https://github.com/apps/giscus 에서 giscus 앱을 이 저장소에 설치해 주세요.")
        return 2

    cats = repo.get("discussionCategories", {}).get("nodes", [])
    cat = None
    for c in cats:
        if c["name"].lower() == args.category.lower() or c["slug"].lower() == args.category.lower():
            cat = c
            break
    if cat is None and cats:
        # Announcements 등 기본 카테고리가 있으면 안내
        print("요청한 카테고리를 찾지 못했습니다. 있는 카테고리:")
        for c in cats:
            print(f"  - {c['name']} ({c['slug']}) id={c['id']}")
        return 2
    if cat is None:
        print("Discussions 카테고리가 없습니다. Discussions 에서 'Comments' 카테고리를 먼저 만들어 주세요.")
        return 2

    cfg = {
        "enabled": True,
        "repo": args.repo,
        "repo_id": repo["id"],
        "category": cat["name"],
        "category_id": cat["id"],
        "mapping": "pathname",
    }
    print(json.dumps(cfg, ensure_ascii=False, indent=2))

    if args.write:
        site = json.loads(SITE_JSON.read_text(encoding="utf-8"))
        site["giscus"] = cfg
        SITE_JSON.write_text(json.dumps(site, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"\n{ SITE_JSON } 의 giscus 설정을 갱신했습니다. build.py 를 다시 실행하세요.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
