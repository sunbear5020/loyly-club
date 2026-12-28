#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""댓글 자동 검열 단위 테스트.

실행:
    cd projects/loyly-club-web
    python3 -m unittest discover -s tools -p "test_*.py" -v
"""
import unittest

from moderate_comments import MAX_LEN, check_comment, is_blocked, process_event


class NormalCommentsPass(unittest.TestCase):
    def test_korean_sauna_review(self):
        text = "라야포르티 다녀왔어요. 화덕이 정말 인상적이었고 사우나 온도도 딱 좋았습니다."
        res = check_comment(text)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["violations"], [])

    def test_scent_and_loyly(self):
        text = "핀란드의 löyly 문화와 세르프 뢰일리가 궁금해요. 편백 향이 좋았어요!"
        self.assertTrue(check_comment(text)["ok"])

    def test_english_review(self):
        text = "Thanks for the detailed review — the lake sauna looks wonderful."
        self.assertTrue(check_comment(text)["ok"])

    def test_khkh_laughter_not_flagged(self):
        text = "ㅋㅋㅋㅋㅋㅋㅋㅋㅋㅋㅋㅋ 이 글 너무 좋아요"  # 12 ㅋ — 도배 임계(15) 미만
        self.assertTrue(check_comment(text)["ok"])

    def test_price_and_dates(self):
        text = "1박 2일로 다녀왔는데 1인 79,000원이었고 2026-12-25에 재방문했어요."
        self.assertTrue(check_comment(text)["ok"])

    def test_reservation_question(self):
        text = "예약은 네이버로 했어요. 주차 공간도 넉넉했어요."
        self.assertTrue(check_comment(text)["ok"])

    def test_spring_words(self):
        text = "수안보 온천은 약알칼리성 황산염천이라고 안내되어 있었습니다."
        self.assertTrue(check_comment(text)["ok"])


class SpamAndSexualBlocked(unittest.TestCase):
    def assertBlocked(self, text, code):
        res = check_comment(text)
        self.assertFalse(res["ok"], f"expected blocked: {text!r}")
        codes = [v["code"] for v in res["violations"]]
        self.assertIn(code, codes, f"{text!r} -> {codes}")

    def test_sexual_korean(self):
        self.assertBlocked("섹스 좋아하는 분 연락주세요", "sexual_ko")
        self.assertBlocked("야한 사진 보고 싶으면 오세요", "sexual_ko")
        self.assertBlocked("출장안마 가능한 분", "sexual_ko")
        self.assertBlocked("오피 가격 안내", "sexual_ko")

    def test_sexual_obfuscated_space(self):
        self.assertBlocked("섹 스 좋아하는 분", "sexual_ko")

    def test_sexual_english(self):
        self.assertBlocked("porn video here", "sexual_en")
        self.assertBlocked("onlyfans link in bio", "sexual_en")

    def test_contact_inducement(self):
        self.assertBlocked("카톡 아이디 abc123 추가해 주세요", "spam_contact")
        self.assertBlocked("텔레그램 @spam_bot 으로 문의", "spam_contact")
        self.assertBlocked("오픈채팅 주세요", "spam_contact")

    def test_link_spam(self):
        self.assertBlocked("https://spam-shop.xyz 에서 싸게 팔아요", "spam_link")
        self.assertBlocked("www.cheap-sauna.com 확인해보세요", "spam_link")
        self.assertBlocked("t.me/spam_channel 들어오세요", "spam_link")

    def test_phone_spam(self):
        self.assertBlocked("010-1234-5678로 연락주세요", "spam_phone")
        self.assertBlocked("010 9876 5432 문자 주세요", "spam_phone")
        self.assertBlocked("02-555-1234로 전화 주세요", "spam_phone")

    def test_loan_gambling(self):
        self.assertBlocked("대출 급전 필요하신 분 연락주세요", "spam_ad")
        self.assertBlocked("바카라 사이트 추천 먹튀 없음", "spam_ad")
        self.assertBlocked("꽁머니 가입코드 안내", "spam_ad")
        self.assertBlocked("online casino bonus", "spam_ad_en")

    def test_repeat_spam(self):
        self.assertBlocked("ㅋ" * 22, "spam_repeat")
        self.assertBlocked("사우나 " * 8, "spam_repeat")

    def test_too_long(self):
        self.assertBlocked("가" * (MAX_LEN + 1), "too_long")

    def test_empty(self):
        self.assertBlocked("   ", "empty")


class EventProcessing(unittest.TestCase):
    def _event(self, body, login="spammer", assoc="NONE", action="created", node_id="DC_123"):
        return {
            "action": action,
            "comment": {
                "id": 1,
                "node_id": node_id,
                "body": body,
                "author_association": assoc,
                "user": {"login": login},
            },
            "discussion": {"node_id": "D_1", "number": 1, "title": "test"},
            "repository": {"full_name": "sunbear5020/loyly-club"},
        }

    def test_normal_comment_allowed(self):
        res = process_event(self._event("라야포르티 다녀왔어요. 좋았습니다."), apply=False)
        self.assertEqual(res["decision"], "allowed")
        self.assertFalse(res["deleted"])

    def test_spam_comment_blocked_dry_run(self):
        res = process_event(self._event("카톡 abc123 주세요"), apply=False)
        self.assertEqual(res["decision"], "blocked")
        self.assertFalse(res["deleted"])
        self.assertTrue(res.get("dry_run"))

    def test_owner_comment_skipped(self):
        res = process_event(self._event("섹스", login="sunbear5020", assoc="OWNER"), apply=False)
        self.assertEqual(res["decision"], "skipped")

    def test_bot_comment_skipped(self):
        res = process_event(self._event("카톡 주세요", login="github-actions[bot]"), apply=False)
        self.assertEqual(res["decision"], "skipped")

    def test_edited_action_processed(self):
        res = process_event(self._event("대출 급전", action="edited"), apply=False)
        self.assertEqual(res["decision"], "blocked")

    def test_irrelevant_action_ignored(self):
        res = process_event(self._event("안녕", action="deleted"), apply=False)
        self.assertEqual(res["decision"], "skipped")


if __name__ == "__main__":
    unittest.main()
