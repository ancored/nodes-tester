"""Доступность OpenAI и Claude, проверки выходного IP группы (geo_consistent — страна по
базе, ip_type — тип IP), ячейки AI-тестов в своде результатов."""

import os
import time
import unittest
from types import SimpleNamespace

from dashboard import data
from nodes_tester.config import BUILTIN_REGIONS, GroupConfig, RatingConfig, StorageConfig, parse_config
from nodes_tester.scoreboard import Scoreboard
from nodes_tester.storage import Storage
from nodes_tester.tests import TestContext
from nodes_tester.tests.ai_access import AnthropicTest, OpenAITest
from tests.helpers import temp_dir

BLOCKED_OPENAI = {"error": {"code": "unsupported_country_region_territory",
                            "message": "Country, region, or territory not supported",
                            "param": None, "type": "request_forbidden"}}


def _resp(status=200, body=None, location=""):
    def as_json():
        if body is None:
            raise ValueError("not json")
        return body
    return SimpleNamespace(status_code=status, json=as_json, headers={"Location": location})


class _Session:
    def __init__(self, answers):
        self.answers = list(answers)
        self.kwargs = []

    def get(self, url, **kwargs):
        self.kwargs.append(kwargs)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def _run(cls, answers, **opts):
    session = _Session(answers)
    ctx = TestContext(session=session, node="n", default_timeout=5)
    return cls(opts).run(ctx), session


class OpenAITestTest(unittest.TestCase):
    def test_allowed(self):
        r, _ = _run(OpenAITest, [_resp(body={"cookie_consent_required": True})] * 3)
        self.assertTrue(r.ok)
        self.assertEqual(r.metrics["verdicts"], ["allowed"] * 3)

    def test_unsupported_country_in_one_attempt_fails(self):
        r, _ = _run(OpenAITest, [_resp(body={"cookie_consent_required": False}),
                                 _resp(403, BLOCKED_OPENAI), _resp(body={"cookie_consent_required": True})])
        self.assertFalse(r.ok)
        self.assertEqual(r.error, "сервис недоступен в регионе")

    def test_unrecognized_answer_fails(self):           # страница проверки Cloudflare
        r, _ = _run(OpenAITest, [_resp(403)], attempts=1)
        self.assertFalse(r.ok)
        self.assertIn("403", r.error)

    def test_network_errors_inconclusive(self):
        r, _ = _run(OpenAITest, [TimeoutError(), _resp(body={"cookie_consent_required": True})],
                    attempts=2)
        self.assertTrue(r.metrics.get("inconclusive"))
        r, _ = _run(OpenAITest, [TimeoutError()] * 2, attempts=2)
        self.assertNotIn("inconclusive", r.metrics)
        self.assertFalse(r.ok)


AUTH = {"type": "error", "error": {"type": "authentication_error",
                                   "message": "x-api-key header is required"}}
FORBIDDEN = {"error": {"type": "forbidden", "message": "Request not allowed"}}


class AnthropicTestTest(unittest.TestCase):
    def test_auth_error_means_allowed(self):
        r, _ = _run(AnthropicTest, [_resp(401, AUTH)], attempts=1)
        self.assertTrue(r.ok)

    def test_forbidden_region(self):
        r, _ = _run(AnthropicTest, [_resp(401, AUTH), _resp(403, FORBIDDEN)], attempts=2)
        self.assertFalse(r.ok)
        self.assertEqual(r.error, "сервис недоступен в регионе")

    def test_challenge_fails(self):                   # страница проверки Cloudflare — не JSON
        r, _ = _run(AnthropicTest, [_resp(403)], attempts=1)
        self.assertFalse(r.ok)


def _row(node, score, ip, cc="NL"):
    return {"node": node, "region": "eu", "score": score, "id": node, "heavy_ok": "",
            "heavy_ts": 0, "exit_ip": ip, "exit_cc": cc, "required": {}}


IPS = {"1.0.0.1": {"country": "NL", "hosting": 1},                 # ДЦ
       "1.0.0.2": {"country": "NL"},                               # домашний
       "1.0.0.3": {"country": "NL", "mobile": 1, "proxy": 1},      # мобильный с признаком прокси
       "1.0.0.4": {"country": "DE"},                               # домашний, по базе DE
       "1.0.0.5": {"country": "NL", "mobile": 1}}                  # мобильный


class StrictExitIpTest(unittest.TestCase):
    def setUp(self):
        self.storage = Storage(StorageConfig(path=os.path.join(temp_dir(), "s.db")))
        self.addCleanup(self.storage.close)
        self.sb = Scoreboard(self.storage, RatingConfig())
        self.sb.rows = {"DC": _row("DC", 90, "1.0.0.1"), "HOME": _row("HOME", 50, "1.0.0.2"),
                        "PROXY": _row("PROXY", 80, "1.0.0.3"), "GEO": _row("GEO", 95, "1.0.0.4"),
                        "MOB": _row("MOB", 40, "1.0.0.5"), "NOINFO": _row("NOINFO", 85, "9.9.9.9")}
        self.sb.set_ip_info(IPS)
        self.sb.set_groups({"eu": set(self.sb.rows)})

    def _cands(self):
        return [c["node"] for c in self.sb.candidates("eu")]

    def _strict(self):
        """Группа как ai: страна выхода по базе совпадает (обязательно), домашний или
        мобильный IP — в приоритете."""
        self.sb.set_policy([GroupConfig("eu", require={"geo_consistent": {}},
                                        prefer={"ip_type": {"kinds": ["residential", "mobile"]}})],
                           BUILTIN_REGIONS)

    def test_not_strict_group_unchanged(self):
        self.assertEqual(self._cands(), ["GEO", "DC", "NOINFO", "PROXY", "HOME", "MOB"])

    def test_strict_prefers_residential_and_mobile_drops_geo_mismatch(self):
        self._strict()
        # GEO — страна по базе другая (провал), NOINFO — сведений нет (не кандидат, но
        # в резерв годится: проверка ещё не провалена). Признак прокси тип не отменяет.
        self.assertEqual(self._cands(), ["PROXY", "HOME", "MOB", "DC"])
        self.assertEqual([c["tier"] for c in self.sb.candidates("eu")], [0, 0, 0, 1])

    def test_low_score_after_wrong_ip_type(self):
        # Домашний с рейтингом ниже tier_floor не обходит дата-центр с хорошим рейтингом.
        self._strict()
        self.sb.tier_floor = 75
        self.assertEqual(self._cands(), ["PROXY", "DC", "HOME", "MOB"])
        self.assertEqual([c["tier"] for c in self.sb.candidates("eu")], [0, 1, 2, 2])

    def test_group_tier_floor_overrides_selection(self):
        self._strict()
        self.sb.tier_floor = 75
        self.sb.policy("eu").tier_floor = 0                 # у группы свой порог
        self.assertEqual(self._cands(), ["PROXY", "HOME", "MOB", "DC"])

    def test_proxy_kind_lets_through_any_proxy_ip(self):
        self.sb.set_policy([GroupConfig("eu", require={"ip_type": {"kinds": ["proxy"]}})],
                           BUILTIN_REGIONS)
        self.assertEqual(self._cands(), ["PROXY"])

    def test_pure_proxy_exit_worse_tier_but_stays_candidate(self):
        # Чистый VPN/прокси (WARP): не проходит residential/mobile — ярус хуже, но из кандидатов
        # не выбывает (ip_type в prefer, не в require). При пустом резерве его всё равно возьмут.
        self.sb.set_ip_info({**IPS, "1.0.0.6": {"country": "NL", "proxy": 1}})
        self.sb.rows["WARP"] = _row("WARP", 88, "1.0.0.6")
        self.sb.set_groups({"eu": set(self.sb.rows)})
        self._strict()
        cands = self.sb.candidates("eu")
        tiers = {c["node"]: c["tier"] for c in cands}
        self.assertIn("WARP", tiers)
        self.assertGreater(tiers["WARP"], tiers["HOME"])

    def _switcher(self, active):
        from nodes_tester.config import SelectionConfig
        from nodes_tester.switcher import Switcher
        sw = Switcher(SelectionConfig(), None, self.sb, "nodes-tester")
        sw.state = {"eu": {"active": active, "last_switch": 0, "rotate_deadline": 4e9}}
        picked = []
        sw._activate = lambda cand, region, st, now, reason: picked.append(
            (cand["node"], reason)) or True
        return sw, picked

    def test_emergency_on_only_residential_falls_back_to_other_ips(self):
        self._strict()
        del self.sb.rows["MOB"]
        sw, picked = self._switcher("HOME")
        sw.evaluate_region("eu", emergency=True)
        self.assertEqual(len(picked), 1)
        self.assertIn(picked[0], [("DC", "emergency"), ("PROXY", "emergency")])

    def test_emergency_prefers_residential(self):
        self._strict()
        del self.sb.rows["PROXY"]
        sw, picked = self._switcher("HOME")
        sw.evaluate_region("eu", emergency=True)
        self.assertEqual(picked, [("MOB", "emergency")])

    def test_quality_moves_to_better_tier_not_to_worse(self):
        self._strict()
        self.sb.set_reserve("eu", ["HOME", "MOB", "DC"])
        sw, picked = self._switcher("DC")
        for _ in range(sw.cfg.confirm_cycles):
            sw.evaluate_region("eu")
        self.assertEqual(picked, [("HOME", "quality")])        # 50 < 90, но домашний
        sw, picked = self._switcher("MOB")
        self.sb.set_reserve("eu", ["DC"])
        for _ in range(sw.cfg.confirm_cycles):
            sw.evaluate_region("eu")
        self.assertEqual(picked, [])                           # 90 > 40, но дата-центр

    def test_required_results_and_exit_ip_persist(self):
        self.sb.set_required_result("DC", "openai", True)
        self.sb.write()
        row = self.storage.load_scores()["DC"]
        self.assertEqual(row["required"]["openai"]["ok"], "1")
        self.assertEqual((row["exit_ip"], row["exit_cc"]), ("1.0.0.1", "NL"))
        self.assertEqual(self.storage.load_ip_info(), {})

    def test_record_takes_exit_ip_from_connectivity(self):
        from nodes_tester.identity import parse_node
        ident = parse_node("DEMO-vless|reality-nl-out [aaaa0001]")
        self.sb.record(ident, "eu", {"connectivity": {"ok": True, "exit_ip": "2.2.2.2", "country": "de"}})
        self.assertEqual((self.sb.rows[ident.raw]["exit_ip"], self.sb.rows[ident.raw]["exit_cc"]),
                         ("2.2.2.2", "DE"))
        self.sb.record(ident, "eu", {"connectivity": {"ok": False}})
        self.assertEqual(self.sb.rows[ident.raw]["exit_ip"], "2.2.2.2")     # прежний выход


class ConfigTest(unittest.TestCase):
    def test_group_require_and_prefer_take_check_ttl(self):
        cfg = parse_config({"checks": {"gemini": {"ttl": "12h"}}, "groups": [
            {"tag": "ai", "strict": True, "require": {"gemini": {}, "openai": {"ttl": "1h"}},
             "prefer": {"ip_type": {"kinds": ["mobile"]}}}]})
        ai = cfg.group("ai")
        self.assertEqual(ai.require, {"gemini": {"ttl": 43200.0, "ttl_jitter": 4320.0},
                                      "openai": {"ttl": 3600.0, "ttl_jitter": 360.0}})
        self.assertEqual(ai.prefer["ip_type"], {"kinds": ["mobile"]})       # без своего срока
        self.assertTrue(ai.strict)

    def test_ip_checks_take_no_group_ttl(self):
        from nodes_tester.config import ConfigError
        for check in ("ip_type", "geo_consistent"):
            with self.subTest(check=check), self.assertRaisesRegex(ConfigError, "ttl"):
                parse_config({"groups": [{"tag": "ai", "require": {check: {"ttl": "1h"}}}]})


class ResultCellsTest(unittest.TestCase):
    def test_ai_cells(self):
        tmp = temp_dir()
        db = os.path.join(tmp, "s.db")
        st = Storage(StorageConfig(path=db))
        try:
            st._db.execute("INSERT INTO nodes (crc, present) VALUES ('abcd1234', 1)")
            st._db.commit()
            st.add_results({"id": "abcd1234", "round": 1, "tests": {
                "connectivity": {"ok": True, "exit_ip": "1.1.1.1", "country": "NL"}}})
            st.add_results({"id": "abcd1234", "round": 1, "tests": {
                "gemini": {"ok": False, "countries": ["NLD", "RUS", "NLD"], "country": "NLD",
                           "error": "Google видит страну RUS"},
                "openai": {"ok": True, "verdicts": ["allowed"]},
                "anthropic": {"ok": False, "inconclusive": True, "error": "сеть: 1/3"}}})
        finally:
            st.close()
        res = data._results(db)
        self.assertEqual(res["tests"][-5:-1], ["gemini", "google_country", "openai", "anthropic"])
        cells = res["rows"][0]["cells"]
        self.assertEqual((cells["gemini"]["ok"], cells["gemini"]["cc"], cells["gemini"]["ai"]), (0, "RU", 1))
        self.assertEqual((cells["openai"]["ok"], cells["openai"]["v"]), (1, "Доступен"))
        self.assertEqual((cells["anthropic"]["unk"], cells["anthropic"]["v"]), (1, "Не определено"))


if __name__ == "__main__":
    unittest.main()
