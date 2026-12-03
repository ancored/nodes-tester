"""Дашборд: свод результатов — последний результат каждого теста со своим временем."""

import sqlite3
import time
import unittest

from dashboard import data as D
from nodes_tester.storage import _SCHEMA


class ResultsTest(unittest.TestCase):
    def _run(self, rows):
        """Строки истории — в настоящую базу: выборку последних делает SQL."""
        con = sqlite3.connect(":memory:")
        con.row_factory = sqlite3.Row
        con.executescript(_SCHEMA)
        con.execute("INSERT INTO nodes (crc, provider, protocol, country) VALUES ('z', 'P', 'vless', 'nl')")
        con.executemany("INSERT INTO results (ts, crc, test, ok, metrics, error) "
                        "VALUES (:ts, :crc, :test, :ok, :metrics, :error)", rows)
        token = D._connection.set(con)
        try:
            return D._results("nodb")
        finally:
            D._connection.reset(token)
            con.close()

    def _row(self, test, ts, _seq=0):
        return {"crc": "z", "test": test, "ok": 1, "metrics": "{}", "error": "",
                "ts": ts, "provider": "P", "protocol": "vless", "country": "nl"}

    def test_latest_result_of_each_test_with_its_time(self):
        now = int(time.time())
        old_latency = self._row("latency", now - 7200)
        old_latency["ok"] = 0
        rows = [old_latency, self._row("connectivity", now - 3600),
                self._row("latency", now)]                    # строки идут по времени
        node = self._run(rows)["rows"][0]
        self.assertEqual(node["cells"]["latency"]["ok"], 1)
        self.assertEqual(node["cells"]["latency"]["ts"], now)
        self.assertEqual(node["cells"]["connectivity"]["ts"], now - 3600)
        self.assertEqual(node["ts"], now)

    def test_same_time_later_row_wins(self):
        now = int(time.time())
        first = self._row("latency", now)
        first["ok"] = 0
        self.assertEqual(self._run([first, self._row("latency", now)])["rows"][0]["cells"]["latency"]["ok"], 1)

    def test_score_spark_keeps_last_points_in_order(self):
        con = sqlite3.connect(":memory:")
        con.row_factory = sqlite3.Row
        con.executescript(_SCHEMA)
        con.executemany("INSERT INTO nodes (crc, present) VALUES (?, ?)",
                        [("z", 1), ("y", 1), ("gone", 0)])
        con.executemany("INSERT INTO score_history (ts, crc, score) VALUES (?, ?, ?)",
                        [(ts, "z", ts) for ts in range(30, 0, -1)] + [(5, "y", 1.25), (9, "gone", 50)])
        token = D._connection.set(con)
        try:
            spark = D._score_spark("nodb")
        finally:
            D._connection.reset(token)
            con.close()
        self.assertEqual(spark, {"y": [1.2], "z": [float(ts) for ts in range(7, 31)]})

    def test_heavy_success_has_no_failure_details(self):
        now = int(time.time())
        rows = [self._row("latency", now, 7), self._row("heavy_download", now + 30, 7)]
        cell = self._run(rows)["rows"][0]["cells"]["heavy_download"]
        self.assertEqual(cell["ok"], 1)
        self.assertNotIn("title", cell)

    def test_failure_keeps_service_error(self):
        row = self._row("connectivity", int(time.time()), 7)
        row.update(ok=0, error="connection refused")
        self.assertEqual(self._run([row])["rows"][0]["cells"]["connectivity"]["title"], "connection refused")

    def test_connectivity_and_whitelist_are_marks(self):
        import json
        now = int(time.time())
        conn = self._row("connectivity", now, 7)
        conn["metrics"] = json.dumps({"country": "NL"})
        wl = self._row("whitelist", now + 300, 7)
        wl["metrics"] = json.dumps({"ips": ["203.0.113.5"], "ip_ok": True, "sni": "vk.com", "sni_ok": True})
        res = self._run([conn, wl])
        row = res["rows"][0]
        self.assertEqual((row["cells"]["connectivity"]["ok"], row["cells"]["connectivity"]["ai"]), (1, 1))
        self.assertNotIn("NL", row["cells"]["connectivity"]["v"])
        self.assertEqual(row["cells"]["whitelist"]["ok"], 1)
        self.assertIn("SNI vk.com: в списке", row["cells"]["whitelist"]["title"])
        self.assertEqual(res["tests"][-1], "whitelist")

    def test_country_from_previous_connection_is_marked(self):
        now = int(time.time())
        ok = self._row("connectivity", now - 1800, 6)
        failed = self._row("connectivity", now, 7)
        failed.update(ok=0, error="timeout")
        row = self._run([ok, failed])["rows"][0]
        self.assertEqual((row["country"], row["country_stale"], row["country_ts"]), ("nl", 1, now - 1800))
        fresh = self._run([self._row("connectivity", now, 7)])["rows"][0]
        self.assertNotIn("country_stale", fresh)

    def test_all_check_columns_even_without_results(self):
        res = self._run([self._row("connectivity", int(time.time()), 7)])
        self.assertEqual(res["tests"][-5:], ["gemini", "google_country", "openai", "anthropic", "whitelist"])
        self.assertNotIn("whitelist", res["rows"][0]["cells"])     # ячейка — прочерк


class _Cfg:
    def __init__(self, db):
        self.path = db
        self.retention = 30 * 86400
        self.retention_days = 30


class LifecycleGraveyardTest(unittest.TestCase):
    """«Жизненный цикл» — только ноды из подписки; удалённые — на «Кладбище».
    Долгожители — только в строю (score > 0, не пауза/карантин/бан)."""

    def setUp(self):
        import os
        from nodes_tester import storage as S
        from tests.helpers import temp_dir
        self.db = os.path.join(temp_dir(), "s.db")
        self.st = S.Storage(_Cfg(self.db))
        now = int(time.time())
        d = 86400
        x = self.st._db.execute
        # crc, present, banned, first_seen, score, garbage-state
        nodes = [("ok", 1, 0, now - 10 * d, 80, None),
                 ("zero", 1, 0, now - 20 * d, 0, None),
                 ("quar", 1, 0, now - 30 * d, 50, "garbage"),
                 ("paus", 1, 0, now - 5 * d, 0, "backoff"),
                 ("ban", 1, 1, now - 40 * d, 70, None),
                 ("gone", 0, 0, now - 15 * d, None, "garbage")]
        for crc, pres, ban, fs, sc, g in nodes:
            x("INSERT INTO nodes (crc, tag, provider, protocol, country, first_seen, "
              "last_seen, present, banned) VALUES (?,?,?,?,?,?,?,?,?)",
              (crc, crc, "P", "vless", "nl", fs, now - (3 * d if not pres else 0), pres, ban))
            if sc is not None:
                x("INSERT INTO scores (crc, node, score, active) VALUES (?,?,?,0)", (crc, crc, sc))
            if g:
                x("INSERT INTO garbage (crc, since, until, reason, streak) VALUES (?,?,?,?,1)",
                  (crc, now - 3600, now + 3600, g))
                x("INSERT INTO node_events (ts, crc, event) VALUES (?,?,?)",
                  (now - 3600, crc, g))
        for i, v in enumerate([60, 90, 40, 0]):              # траектория удалённой
            x("INSERT INTO score_history (ts, crc, score) VALUES (?,?,?)",
              (now - 10 * d + i * 3600, "gone", v))
        x("INSERT INTO node_events (ts, crc, event) VALUES (?,?,'removed')", (now - 3 * d, "gone"))
        self.st._db.commit()
        self.now, self.d = now, d

    def tearDown(self):
        self.st.close()

    def test_garbage_table_excludes_removed(self):
        ev = D._event_stats(self.db)
        crcs = {r["crc"] for r in D._garbage_table(self.db, ev)}
        self.assertEqual(crcs, {"quar", "paus"})

    def test_longevity_only_in_service(self):
        ev = D._event_stats(self.db)
        longevity, dropouts = D._degradation(self.db, ev)
        self.assertEqual([r["crc"] for r in longevity], ["ok"])
        self.assertEqual({r["crc"] for r in dropouts}, {"quar"})   # удалённая исключена

    def test_graveyard(self):
        ev = D._event_stats(self.db)
        g = D._graveyard(self.db, ev, 30)
        self.assertEqual(len(g), 1)
        r = g[0]
        self.assertEqual(r["crc"], "gone")
        self.assertEqual(r["peak"], 90)
        self.assertEqual(r["last"], 0)
        self.assertEqual(r["spark"], [60, 90, 40, 0])
        self.assertEqual(r["cause"], "quarantine")
        self.assertEqual(r["garbage_count"], 1)
        self.assertAlmostEqual(r["lifespan"], 12 * self.d, delta=5)
        self.assertAlmostEqual(r["purge_in"], 27 * self.d, delta=5)

    def test_downsample(self):
        self.assertEqual(D._downsample([1, 2, 3], 5), [1, 2, 3])
        out = D._downsample(list(range(100)), 30)
        self.assertEqual(len(out), 30)
        self.assertEqual((out[0], out[-1]), (0, 99))

    def test_user_and_tester_traffic_are_separate(self):
        from types import SimpleNamespace
        x = self.st._db.execute
        x("INSERT INTO traffic (ts,crc,up,down,conns,is_tester) VALUES (?,?,?,?,?,?)",
          (self.now, "ok", 100, 200, 1, 0))
        x("INSERT INTO traffic (ts,crc,up,down,conns,is_tester) VALUES (?,?,?,?,?,?)",
          (self.now + 1, "ok", 30, 40, 1, 1))
        x("INSERT INTO results (ts,crc,test,ok,metrics) VALUES (?,?,?,?,?)",
          (self.now, "ok", "download", 1, '{"downloaded":10000000}'))
        x("INSERT INTO results (ts,crc,test,ok,metrics) VALUES (?,?,?,?,?)",
          (self.now, "ok", "heavy_download", 0, '{"downloaded":5000000}'))
        x("INSERT INTO results (ts,crc,test,ok,metrics) VALUES (?,?,?,?,?)",
          (self.now - 90000, "ok", "download", 1, '{"downloaded":10000000}'))
        self.st._db.commit()
        data = D._collect(SimpleNamespace(storage=_Cfg(self.db)))
        self.assertEqual(data["traffic_user_totals"], {"up": 100, "down": 200, "total": 300})
        self.assertEqual(data["traffic_tester_totals"], {"up": 30, "down": 40, "total": 70})
        self.assertEqual(data["traffic_test_download_24h"]["down"], 15000000)
        self.assertEqual(data["traffic_test_download_24h"]["tests"], 2)
        self.assertEqual(data["traffic_range"]["start"], self.now)
        self.assertEqual(data["traffic_tester_range"]["start"], self.now + 1)

    def test_removed_nodes_only_in_archive(self):
        from types import SimpleNamespace
        x = self.st._db.execute
        x("INSERT INTO nodes (crc, tag, provider, first_seen, title) VALUES ('new', 'new', 'P', ?, 'NL 1')",
          (self.now,))
        x("UPDATE nodes SET title = 'DE old' WHERE crc = 'gone'")
        for crc in ("ok", "gone", "stale"):
            x("INSERT INTO results (ts,crc,test,ok,metrics) VALUES (?,?,?,?,?)",
              (self.now, crc, "latency", 1, '{"ttfb_ms": 50}'))
        x("INSERT INTO activations (ts,region,crc,tag,reason,score,prev) VALUES (?,?,?,?,?,?,?)",
          (self.now, "eu", "ok", "ok", "quality", 80, "gone"))
        self.st._db.commit()
        cfg = SimpleNamespace(storage=_Cfg(self.db), nodes_file="")
        data = D._collect(cfg)
        self.assertNotIn("graveyard", data)
        nodes = {n["crc"]: n for n in data["nodes"]}
        self.assertNotIn("gone", nodes)
        self.assertEqual(nodes["new"]["title"], "NL 1")   # собрана конвейером, тестер ещё не сверил
        self.assertIsNone(nodes["ok"]["title"])
        rows = {r["crc"]: r.get("removed") for r in data["results"]["rows"]}
        self.assertEqual(rows, {"ok": None})              # в /api/data только текущие ноды
        self.assertEqual(data["history"][0]["prev_tag"], "gone")
        arch = D.collect_graveyard(cfg)
        self.assertEqual([(g["crc"], g["title"]) for g in arch["graveyard"]], [("gone", "DE old")])
        detail = D.node_detail(cfg, "gone")
        self.assertEqual((detail["node"]["crc"], detail["node"]["title"]), ("gone", "DE old"))
        self.assertEqual(detail["result"]["cells"]["latency"]["ok"], 1)
        self.assertEqual([s["score"] for s in detail["score_history"]], [0.0, 40.0, 90.0, 60.0])
        self.assertTrue(any(e["event"] == "removed" for e in detail["events"]))

    def test_graveyard_endpoint_and_http_gzip(self):
        import gzip
        import json
        import threading
        import urllib.request
        from dashboard.server import build_app
        from dashboard.webapp import make_server
        from tests.helpers import load_test_config, temp_dir
        cfg = load_test_config(temp_dir(), storage={"path": self.db, "retention": "30d"})
        # Увеличим ответ > 1 КБ, чтобы сработало сжатие gzip.
        self.st._db.executemany(
            "INSERT INTO nodes (crc, tag, provider, protocol, country, present) VALUES (?,?,?,?,?,1)",
            [(f"n{i:07d}.00000001", f"P-vless-out [n{i:07d}.00000001]", "P", "vless", "nl") for i in range(25)])
        self.st._db.commit()
        app = build_app(cfg)
        r_data = app.handle("GET", "/api/data", {}, b"")
        self.assertEqual(r_data.status, 200)
        self.assertNotIn("graveyard", json.loads(r_data.body))
        r_arch = app.handle("GET", "/api/graveyard", {}, b"")
        self.assertEqual(r_arch.status, 200)
        self.assertEqual([g["crc"] for g in json.loads(r_arch.body)["graveyard"]], ["gone"])

        httpd = make_server(app, "127.0.0.1", 0)
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            port = httpd.server_address[1]
            url = f"http://127.0.0.1:{port}/api/data"
            req = urllib.request.Request(url, headers={"Accept-Encoding": "gzip, deflate"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                self.assertEqual(resp.headers.get("Content-Encoding"), "gzip")
                self.assertIn("Accept-Encoding", resp.headers.get("Vary", ""))
                body = json.loads(gzip.decompress(resp.read()))
                self.assertNotIn("graveyard", body)
            for hdrs in ({}, {"Accept-Encoding": "gzip;q=0"}):
                with urllib.request.urlopen(urllib.request.Request(url, headers=hdrs), timeout=5) as resp:
                    self.assertIsNone(resp.headers.get("Content-Encoding"))
                    self.assertNotIn("graveyard", json.loads(resp.read()))
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_client_groups_from_whnodes(self):
        import json
        import os
        from types import SimpleNamespace
        tag = "WH-SNI-vless|reality-out [bbbb0002.00000002]"
        wh = os.path.join(os.path.dirname(self.db), "whnodes.json")
        with open(wh, "w", encoding="utf-8") as fh:
            json.dump({"outbounds": [{"type": "selector", "tag": "global-auto-out", "outbounds": ["whitelist-auto-out"]},
                                     {"type": "urltest", "tag": "whitelist-auto-out", "outbounds": [tag]},
                                     {"type": "vless", "tag": tag, "server": "192.0.2.1"}]}, fh)
        self.st._db.execute("INSERT INTO nodes (crc, tag, provider, present) VALUES (?, ?, ?, 1)",
                            ("bbbb0002.00000002", tag, "WH-SNI"))
        self.st._db.commit()
        data = D._collect(SimpleNamespace(storage=_Cfg(self.db), whnodes_file=wh))
        node = next(n for n in data["nodes"] if n["crc"] == "bbbb0002.00000002")
        self.assertEqual((node["provider"], node["client_groups"], node["groups"]), ("WH-SNI", ["whitelist"], []))

    def test_node_detail_connectivity_metrics_and_http(self):
        import json
        from dashboard.server import build_app
        from tests.helpers import load_test_config, temp_dir

        crc = "aaaa1111.bbbb2222"
        tag = f"P-vless-out [{crc}]"
        x = self.st._db.execute
        x("INSERT INTO nodes (crc, tag, provider, protocol, country, server, present, payload) VALUES (?,?,?,?,?,?,1,?)",
          (crc, tag, "P", "vless", "nl", "198.51.100.1", json.dumps({"type": "vless", "server": "198.51.100.1", "server_port": 443})))
        x("INSERT INTO results (ts, crc, test, ok, metrics) VALUES (?,?,?,?,?)",
          (self.now, crc, "connectivity", 1, json.dumps({"exit_ip": "203.0.113.10", "country": "NL"})))
        x("INSERT INTO ip_info (ip, asn, as_name, isp, org, country, mobile, proxy, hosting, ts) VALUES (?,?,?,?,?,?,?,?,?,?)",
          ("203.0.113.10", 1136, "KPN", "KPN", "KPN", "NL", 0, 0, 0, self.now))
        x("INSERT INTO score_history (ts, crc, score) VALUES (?,?,?)", (self.now, crc, 85.0))
        self.st._db.commit()

        cfg = load_test_config(temp_dir(), storage={"path": self.db, "retention": "30d"}, admin={"token": "secret", "public_read": True})
        app = build_app(cfg)
        r_hist = app.handle("GET", f"/api/nodes/{crc}/score-history", {}, b"")
        self.assertEqual(r_hist.status, 200)
        hist = json.loads(r_hist.body)
        self.assertEqual(hist["node"]["exit_ip"], "203.0.113.10")
        self.assertEqual(hist["result"]["ip_kind"], "residential")
        self.assertTrue(hist["node"]["route"])

        r_det = app.handle("GET", f"/api/nodes/{crc}/details", {"Authorization": "Bearer secret"}, b"")
        self.assertEqual(r_det.status, 200)
        self.assertEqual(json.loads(r_det.body)["fragment"]["tag"], tag)

        for bad_metrics in ("{bad", "null"):
            x("UPDATE results SET metrics = ? WHERE crc = ? AND test = 'connectivity'", (bad_metrics, crc))
            self.st._db.commit()
            detail = D.node_detail(cfg, crc)
            self.assertEqual(detail["node"]["crc"], crc)


if __name__ == "__main__":
    unittest.main()
