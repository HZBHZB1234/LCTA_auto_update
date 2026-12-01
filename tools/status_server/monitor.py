"""后台监控循环: 按调度执行遍历,响应手动触发。"""
from __future__ import annotations

import datetime
import logging
import threading
from datetime import timedelta

from .checker import Checker
from .config import ScheduleConfig
from .schedule import beijing_now, next_check_at


_logger = logging.getLogger(__name__)


def monitor_loop(
    checker: Checker,
    schedule: ScheduleConfig,
    manual_event: threading.Event,
    retry_interval: int = 300,
) -> None:
    next_check: datetime.datetime | None = None
    while True:
        if manual_event.is_set():
            manual_event.clear()
            _logger.info("收到手动触发,立即执行遍历")
            checker.run()
            next_check = None
        now = beijing_now()
        if next_check is None or now >= next_check:
            checker.run()
            pending = checker.pending_verification
            if pending:
                # 新 token 的本地化资产还没上传: 窗口内/外都按短周期重试,
                # 直到 CDN 就绪后正常发布并派发。
                next_check = beijing_now() + timedelta(seconds=retry_interval)
                _logger.info(
                    "token %s 尚未通过资产校验, %d 秒后重试",
                    pending,
                    retry_interval,
                )
            elif schedule.enabled:
                next_check = next_check_at(beijing_now(), schedule)
            else:
                next_check = beijing_now() + timedelta(seconds=schedule.interval)
        remaining = max(1.0, (next_check - beijing_now()).total_seconds())
        manual_event.wait(timeout=min(remaining, 3600))
