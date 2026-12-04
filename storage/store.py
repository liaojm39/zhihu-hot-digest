"""存储抽象层与本地文件实现。

为后续接入 CloudBase 数据库 / 对象存储预留统一接口；
当前默认使用 LocalFileStore，保持与原有 data/ 目录结构完全兼容。
"""
from __future__ import annotations

import json
import os
import pathlib
import tempfile
import time
from abc import ABC, abstractmethod
from typing import Any


def atomic_write_text(path: pathlib.Path, content: str) -> None:
    """同目录唯一临时文件 + fsync + os.replace；兼容 Windows 瞬时文件锁。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    tmp_path = pathlib.Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        for attempt in range(5):
            try:
                os.replace(tmp_path, path)
                return
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.4 * (attempt + 1))
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def atomic_write_json(path: pathlib.Path, data: Any) -> None:
    """原子写 JSON（UTF-8，不转义中文）。"""
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2))


class BriefStore(ABC):
    """简报与条目池存储接口。"""

    @abstractmethod
    def get_brief(self, issue_date: str) -> dict | None: ...

    @abstractmethod
    def put_brief(self, issue_date: str, data: dict) -> None: ...

    @abstractmethod
    def get_archive(self, issue_date: str) -> dict | None: ...

    @abstractmethod
    def put_archive(self, issue_date: str, data: dict) -> None: ...

    @abstractmethod
    def get_pool(self, issue_date: str) -> list: ...

    @abstractmethod
    def put_pool(self, issue_date: str, items: list) -> None: ...


class LocalFileStore(BriefStore):
    """基于本地 data/ 目录的文件存储实现。"""

    def __init__(self, data_dir: pathlib.Path):
        self.data_dir = pathlib.Path(data_dir)

    def _read_json(self, path: pathlib.Path) -> Any | None:
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return None

    def brief_path(self, issue_date: str) -> pathlib.Path:
        return self.data_dir / f"brief_{issue_date}.json"

    def archive_path(self, issue_date: str) -> pathlib.Path:
        return self.data_dir / "archive" / f"{issue_date}.json"

    def pool_path(self, issue_date: str) -> pathlib.Path:
        return self.data_dir / f"item_pool_{issue_date}.json"

    def get_brief(self, issue_date: str) -> dict | None:
        data = self._read_json(self.brief_path(issue_date))
        return data if isinstance(data, dict) else None

    def put_brief(self, issue_date: str, data: dict) -> None:
        atomic_write_json(self.brief_path(issue_date), data)

    def get_archive(self, issue_date: str) -> dict | None:
        data = self._read_json(self.archive_path(issue_date))
        return data if isinstance(data, dict) else None

    def put_archive(self, issue_date: str, data: dict) -> None:
        atomic_write_json(self.archive_path(issue_date), data)

    def get_pool(self, issue_date: str) -> list:
        data = self._read_json(self.pool_path(issue_date))
        if isinstance(data, dict) and data.get("date") == issue_date and isinstance(data.get("items"), list):
            return data["items"]
        return data if isinstance(data, list) else []

    def put_pool(self, issue_date: str, items: list) -> None:
        atomic_write_json(self.pool_path(issue_date), {"date": issue_date, "items": items})
