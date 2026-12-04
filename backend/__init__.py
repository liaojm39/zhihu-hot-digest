"""后端设计配套模块：配额账本 + 自动富化调度器。

纯标准库，不引入任何运行依赖；可直接被 app.py 导入。
"""
from .quota_ledger import QuotaLedger, Reservation, DEFAULT_LIMITS, DEFAULT_STAGE_BUDGETS
from .enrichment_scheduler import (
    EnrichmentScheduler, EnrichmentConfig, EnrichmentReport,
    coverage, merge_updates, missing_fields, ENRICH_FIELDS, COVERAGE_WEIGHTS,
)

from .app_integration import install, Integration, default_config

__all__ = [
    "QuotaLedger", "Reservation", "DEFAULT_LIMITS", "DEFAULT_STAGE_BUDGETS",
    "EnrichmentScheduler", "EnrichmentConfig", "EnrichmentReport",
    "coverage", "merge_updates", "missing_fields",
    "ENRICH_FIELDS", "COVERAGE_WEIGHTS",
    "install", "Integration", "default_config",
]
