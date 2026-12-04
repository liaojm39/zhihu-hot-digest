# -*- coding: utf-8 -*-
"""共享 JSON 存储、Web 只读与受保护离线任务入口的回归测试。"""
import json
import os
import pathlib
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app  # noqa: E402
from tests._app_state import AppStateTestCase  # noqa: E402

DATE = "2026-12-05"
REMOTE_BASE = "https://storage.example.com/public"


def brief():
    return {
        "date": DATE,
        "source": "cache",
        "items": [{
            "rank": 1,
            "title": "共享简报",
            "background": "完整背景",
        }],
    }


class TestSharedData(AppStateTestCase):
    def setUp(self):
        super().setUp()
        app.DATA_DIR = self.tmp_path
        app.DATA_REMOTE_BASE_URL = REMOTE_BASE
        app.DATA_REMOTE_TTL_SECONDS = 60
        app.JOB_TRIGGER_TOKEN = "job-test-token"
        app._REMOTE_DATA_CACHE.clear()

    def tearDown(self):
        app._REMOTE_DATA_CACHE.clear()
        with app._STATE_LOCK:
            app._JOB_STATE.update({
                "running": False,
                "finished_at": "",
                "ok": False,
                "error": "",
                "date": "",
                "brief": None,
                "weekly": None,
            })
        super().tearDown()

    def test_remote_brief_url_is_https_and_date_scoped(self):
        self.assertEqual(
            app._remote_data_url("brief", DATE),
            f"{REMOTE_BASE}/digest/brief_{DATE}.json",
        )
        app.DATA_REMOTE_BASE_URL = "http://storage.example.com/public"
        self.assertEqual(app._remote_data_url("brief", DATE), "")

    def test_load_remote_today_brief_atomically_caches_local_copy(self):
        remote = brief()
        with mock.patch.object(app, "today_str", return_value=DATE), \
                mock.patch.object(app, "_fetch_remote_data", return_value=remote) as fetched, \
                mock.patch.object(app, "atomic_write_json") as written:
            self.assertIs(app._load_remote_today_brief(), remote)
        fetched.assert_called_once()
        self.assertEqual(written.call_args.args[0], app.cache_path())
        self.assertIs(written.call_args.args[1], remote)

    def test_read_only_web_prefers_shared_brief_and_never_starts_generation(self):
        with mock.patch.dict(os.environ, {"READ_ONLY_WEB": "1"}, clear=False), \
                mock.patch.object(app, "MOCK_MODE", False), \
                mock.patch.object(app, "load_today_cache", return_value=None), \
                mock.patch.object(app, "_load_remote_today_brief", return_value=brief()), \
                mock.patch.object(app, "_start_background_refresh", side_effect=AssertionError("只读 Web 不得触发生成")):
            self.assertEqual(app.get_brief(), brief())

    def test_read_only_web_without_shared_data_returns_fallback(self):
        sentinel = {"date": DATE, "source": "fallback", "items": []}
        with mock.patch.dict(os.environ, {"READ_ONLY_WEB": "1"}, clear=False), \
                mock.patch.object(app, "MOCK_MODE", False), \
                mock.patch.object(app, "load_today_cache", return_value=None), \
                mock.patch.object(app, "_load_remote_today_brief", return_value=None), \
                mock.patch.object(app, "_fallback_with_refresh_state", return_value=sentinel), \
                mock.patch.object(app, "_start_background_refresh", side_effect=AssertionError("只读 Web 不得触发生成")):
            self.assertIs(app.get_brief(), sentinel)

    def test_archive_falls_back_to_shared_json(self):
        archived = {"date": "2026-12-04", "items": [{"title": "历史归档"}]}
        with mock.patch.object(app, "_fetch_remote_data", return_value=archived), \
                mock.patch.object(app, "atomic_write_json") as written:
            self.assertEqual(app.load_archive("2026-12-04"), archived)
        self.assertEqual(written.call_args.args[0], app.DATA_DIR / "archive" / "2026-12-04.json")

    def test_weekly_route_uses_shared_json_first(self):
        weekly = {
            "dates": [DATE],
            "type_counts": {"dispute": 1, "consensus": 0, "verify": 0},
            "top_disputes": [],
        }
        with mock.patch.object(app, "_fetch_remote_data", return_value=weekly):
            response = app.app.test_client().get("/weekly/data.js")
        self.assertEqual(response.status_code, 200)
        self.assertIn("window.WEEKLY_DATA", response.get_data(as_text=True))
        self.assertEqual(json.loads(response.get_data(as_text=True).split("=", 1)[1].rstrip(";\n"))["dates"], [DATE])

    def test_job_routes_require_internal_token(self):
        client = app.app.test_client()
        self.assertEqual(client.post("/jobs/daily").status_code, 401)
        self.assertEqual(client.get("/jobs/daily/result").status_code, 401)

    def test_job_trigger_returns_accepted_without_waiting_for_generation(self):
        class FakeThread:
            def __init__(self, target, daemon):
                self.target = target
                self.daemon = daemon

            def start(self):
                return None

        client = app.app.test_client()
        with mock.patch.object(app, "ZHIHU_ACCESS_SECRET", "test-secret"), \
                mock.patch.object(app.threading, "Thread", FakeThread):
            response = client.post(
                "/jobs/daily",
                headers={"Authorization": "Bearer job-test-token"},
            )
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json, {"ok": True, "running": True, "started": True})

    def test_job_result_returns_brief_and_weekly_only_after_success(self):
        weekly = {"dates": [DATE], "type_counts": {}, "top_disputes": []}
        with app._STATE_LOCK:
            app._JOB_STATE.update({
                "running": False,
                "ok": True,
                "error": "",
                "date": DATE,
                "brief": brief(),
                "weekly": weekly,
                "finished_at": "2026-12-05 09:00:00",
            })
        response = app.app.test_client().get(
            "/jobs/daily/result",
            headers={"Authorization": "Bearer job-test-token"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json["ok"])
        self.assertEqual(response.json["brief"]["date"], DATE)
        self.assertEqual(response.json["weekly"], weekly)


if __name__ == "__main__":
    unittest.main()
