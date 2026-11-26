import sys
import unittest
from pathlib import Path

# 允许在隔离模式（python3 -I）下从 backend 根目录解析 src 命名空间包。
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.domain import ledger, scenario
from src.domain.fixtures import FIXTURES


def entry(page, generation, event="torn", before="旧内容 07:10", after="新内容 07:20"):
    return {"page": page, "generation": generation, "event": event,
            "before": before, "after": after}


def session(session_id, *entries):
    return {"session": session_id, "entries": list(entries)}


def run(payload):
    scenario.validate(payload)
    return scenario.run(payload, 6)


class VoucherReconcileTests(unittest.TestCase):
    def test_all_pages_recoverable_with_voucher_adopts_whole_session(self):
        payload = {"sessions": [session("KQ-01", entry("P1", 1))],
                   "vouchers": ["KQ-01"]}
        result = run(payload)
        ledger_row = result["session_rows"][0]
        self.assertEqual(ledger_row["结论"], ledger.SESSION_RECOVERED)
        self.assertEqual(ledger_row["凭证状态"], ledger.VOUCHER_PRESENT)
        self.assertEqual(result["metrics"]["整笔恢复"], 1)
        self.assertTrue(all(row["是否采用"] == ledger.PAGE_ADOPTED for row in result["rows"]))

    def test_one_unrecoverable_page_holds_back_every_page(self):
        # 同代副本冲突：两份有效内容冲突，页级处置为隔离，整笔必须一起隔离。
        payload = {"sessions": [session(
            "KQ-01", entry("P1", 1, "torn"), entry("P2", 2, "disagree"))],
            "vouchers": ["KQ-01"]}
        result = run(payload)
        ledger_row = result["session_rows"][0]
        self.assertEqual(ledger_row["结论"], ledger.SESSION_ISOLATED)
        self.assertEqual(ledger_row["受阻页"], 1)
        self.assertIn("P2 无法复原", ledger_row["卡点说明"])
        # 即使 P1 的副本本身可复原，也不能只恢复半笔。
        self.assertTrue(all(row["是否采用"] == ledger.PAGE_HELD for row in result["rows"]))
        self.assertEqual({row["页号"] for row in result["rows"]}, {"P1", "P2"})

    def test_missing_voucher_isolates_even_when_pages_recoverable(self):
        payload = {"sessions": [session("KQ-01", entry("P1", 1))], "vouchers": []}
        result = run(payload)
        ledger_row = result["session_rows"][0]
        self.assertEqual(ledger_row["结论"], ledger.SESSION_ISOLATED)
        self.assertEqual(ledger_row["凭证状态"], ledger.VOUCHER_MISSING)
        self.assertIn("落盘凭证未到", ledger_row["卡点说明"])
        self.assertEqual(result["metrics"]["凭证未到"], 1)
        self.assertTrue(all(row["是否采用"] == ledger.PAGE_HELD for row in result["rows"]))

    def test_shared_page_cascade_and_unrelated_session_recovers(self):
        payload = {"sessions": [
            session("KQ-01", entry("S1", 1, "complete")),
            # KQ-02 在共用页 S1 上双份损坏，整笔隔离。
            session("KQ-02", entry("S1", 2, "both"), entry("S2", 3, "torn")),
            # KQ-03 依赖同一张共用页 S1，即使该页副本可修复也要随上游隔离。
            session("KQ-03", entry("S1", 4, "torn")),
            # KQ-04 与隔离链无关，照常恢复。
            session("KQ-04", entry("S9", 5, "torn")),
        ], "vouchers": ["KQ-01", "KQ-02", "KQ-03", "KQ-04"]}
        result = run(payload)
        rows = {row["启闭号"]: row for row in result["session_rows"]}
        self.assertEqual(rows["KQ-01"]["结论"], ledger.SESSION_RECOVERED)
        self.assertEqual(rows["KQ-02"]["结论"], ledger.SESSION_ISOLATED)
        self.assertEqual(rows["KQ-03"]["结论"], ledger.SESSION_ISOLATED)
        self.assertIn("上游会话 KQ-02 已隔离", rows["KQ-03"]["卡点说明"])
        self.assertEqual(rows["KQ-04"]["结论"], ledger.SESSION_RECOVERED)
        # 隔离笔内可复原的 S2 也不得采用。
        held = {(r["启闭号"], r["页号"]) for r in result["rows"]
                if r["是否采用"] == ledger.PAGE_HELD}
        self.assertEqual(held, {("KQ-02", "S1"), ("KQ-02", "S2"), ("KQ-03", "S1")})

    def test_late_voucher_replay_adopts_previously_blocked_session(self):
        def build(late):
            payload = {"sessions": [session("KQ-01", entry("P1", 1, "torn")),
                                    session("KQ-02", entry("P2", 2, "torn"))],
                       "vouchers": ["KQ-01"], "late_vouchers": late}
            return run(payload)

        first = build([])
        first_rows = {row["启闭号"]: row for row in first["session_rows"]}
        self.assertEqual(first_rows["KQ-01"]["结论"], ledger.SESSION_RECOVERED)
        self.assertEqual(first_rows["KQ-02"]["结论"], ledger.SESSION_ISOLATED)
        self.assertEqual(first_rows["KQ-02"]["凭证状态"], ledger.VOUCHER_MISSING)

        replay = build(["KQ-02"])
        replay_rows = {row["启闭号"]: row for row in replay["session_rows"]}
        self.assertEqual(replay_rows["KQ-02"]["结论"], ledger.SESSION_RECOVERED)
        self.assertEqual(replay_rows["KQ-02"]["凭证状态"], ledger.VOUCHER_LATE)
        self.assertEqual(replay["metrics"]["晚到凭证"], 1)
        self.assertIn("KQ-02", replay["replay_note"])
        # 复演是新的结果对象，首批结果不被改写。
        self.assertNotEqual(first["summary"], replay["summary"])
        self.assertIsNone(first["replay_note"])

    def test_fixture_chain_covers_cascade_and_replay(self):
        first = next(f for f in FIXTURES if f["code"] == "GT-N1-1125")
        replay = next(f for f in FIXTURES if f["code"] == "GT-N1-1126")
        first_result = run(first["payload"])
        replay_result = run(replay["payload"])
        first_ledger = {row["启闭号"]: row for row in first_result["session_rows"]}
        replay_ledger = {row["启闭号"]: row for row in replay_result["session_rows"]}
        # KQ-03 缺页隔离，KQ-04 因共用页级联隔离，KQ-05 凭证未到隔离，KQ-06 无关照常恢复。
        self.assertEqual(first_ledger["KQ-03"]["结论"], ledger.SESSION_ISOLATED)
        self.assertEqual(first_ledger["KQ-04"]["结论"], ledger.SESSION_ISOLATED)
        self.assertEqual(first_ledger["KQ-05"]["凭证状态"], ledger.VOUCHER_MISSING)
        self.assertEqual(first_ledger["KQ-06"]["结论"], ledger.SESSION_RECOVERED)
        # 复演补入晚到凭证后 KQ-05 恢复，隔离链结论不变。
        self.assertEqual(replay_ledger["KQ-05"]["结论"], ledger.SESSION_RECOVERED)
        self.assertEqual(replay_ledger["KQ-05"]["凭证状态"], ledger.VOUCHER_LATE)
        self.assertEqual(replay_ledger["KQ-03"]["结论"], ledger.SESSION_ISOLATED)
        self.assertEqual(replay_ledger["KQ-04"]["结论"], ledger.SESSION_ISOLATED)

    def test_legacy_page_format_remains_supported(self):
        fixture = next(f for f in FIXTURES if f["code"] == "GT-N1-1124")
        result = run(fixture["payload"])
        self.assertNotIn("session_rows", result)
        self.assertEqual(result["metrics"], {"已修复": 1, "隔离页": 2, "原页通过": 2})
        self.assertEqual(len(result["rows"]), 5)


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.payload = next(f for f in FIXTURES if f["code"] == "GT-N1-1125")["payload"]

    def assert_invalid(self, mutate, fragment):
        import copy
        payload = copy.deepcopy(self.payload)
        mutate(payload)
        with self.assertRaises(ValueError) as ctx:
            scenario.validate(payload)
        self.assertIn(fragment, str(ctx.exception))

    def test_duplicate_session_id(self):
        self.assert_invalid(lambda p: p["sessions"][1].__setitem__("session", "KQ-01"), "重复")

    def test_shared_page_generation_must_advance_in_order(self):
        self.assert_invalid(lambda p: p["sessions"][3]["entries"][0].__setitem__("generation", 4),
                            "代次须沿启闭顺序递增")

    def test_duplicate_page_inside_session(self):
        def mutate(p):
            p["sessions"][2]["entries"].append(dict(p["sessions"][2]["entries"][1]))
        self.assert_invalid(mutate, "内页号")

    def test_unknown_and_duplicate_vouchers(self):
        self.assert_invalid(lambda p: p["vouchers"].append("NOPE"), "未知启闭号")
        self.assert_invalid(lambda p: p["vouchers"].append("KQ-01"), "不可重复登记")

    def test_late_voucher_rules(self):
        self.assert_invalid(lambda p: p.__setitem__("late_vouchers", ["NOPE"]), "未知启闭号")
        self.assert_invalid(lambda p: p.__setitem__("late_vouchers", ["KQ-01"]), "晚到凭证")

    def test_payload_must_be_object(self):
        with self.assertRaises(ValueError):
            scenario.normalize([])


if __name__ == "__main__":
    unittest.main()
