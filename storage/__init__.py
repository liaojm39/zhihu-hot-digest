"""存储抽象层：统一简报缓存、条目池、归档与配额状态读写。"""
from .store import BriefStore, LocalFileStore, atomic_write_json, atomic_write_text

__all__ = [
    "BriefStore",
    "LocalFileStore",
    "atomic_write_json",
    "atomic_write_text",
]
