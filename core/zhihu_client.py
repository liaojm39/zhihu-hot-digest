"""知乎开放平台 API 客户端（纯标准库，无 Flask 依赖）。"""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from typing import Callable


class UpstreamError(Exception):
    """上游（知乎 API / 大模型）调用失败。"""


class ZhihuClient:
    """封装知乎开放平台热榜、站内搜索、全网搜索接口。"""

    def __init__(
        self,
        base_url: str,
        access_secret: str,
        timeout: int = 30,
        quota_attempt: Callable[[str], bool] | None = None,
        logger: Callable[[str], None] | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.access_secret = access_secret
        self.timeout = timeout
        self._quota_attempt = quota_attempt or (lambda _kind: True)
        self._log = logger or (lambda _msg: None)

    def headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.access_secret}",
            "X-Request-Timestamp": str(int(time.time())),
            "Content-Type": "application/json",
        }

    def get(self, path: str, params: dict | None = None) -> dict:
        """GET 知乎开放平台接口，返回 Data 字段；任何异常都抛 UpstreamError。"""
        url = self.base_url + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers=self.headers(), method="GET")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except UpstreamError:
            raise
        except Exception as exc:
            raise UpstreamError(f"知乎接口请求失败 {path}：{exc}") from exc

        if str(body.get("Code")).strip() != "0":
            raise UpstreamError(
                f"知乎接口返回错误码 {body.get('Code')}（{body.get('Message', '')}）：{path}"
            )
        data = body.get("Data")
        return data if isinstance(data, dict) else {}

    @staticmethod
    def items_of(data: dict) -> list:
        items = data.get("Items")
        return items if isinstance(items, list) else []

    def hot_list(self, limit: int = 10) -> list[dict]:
        """取当日热榜。"""
        if not self._quota_attempt("hot_list"):
            raise UpstreamError("热榜接口当日配额已达上限（配额守卫）")
        data = self.get("/api/v1/content/hot_list", {"Limit": limit})
        items = [x for x in self.items_of(data) if isinstance(x, dict)]
        self._log(f"热榜接口返回 {len(items)} 条")
        return items[:limit]

    def search(self, query: str, count: int = 8) -> list[dict]:
        """站内搜索该热点的回答素材。"""
        if not self._quota_attempt("search"):
            raise UpstreamError("搜索接口当日配额已达上限（配额守卫）")
        data = self.get("/api/v1/content/zhihu_search", {"Query": query, "Count": count})
        return [x for x in self.items_of(data) if isinstance(x, dict)]

    def web_search(self, query: str, count: int = 5) -> list:
        """全网搜索该热点的站外一手材料。"""
        if not self._quota_attempt("web_search"):
            raise UpstreamError("全网搜索当日配额已达上限（配额守卫）")
        data = self.get("/api/v1/content/global_search", {"Query": query, "Count": count})
        return self.items_of(data)
