"""Scheduled jobs, run by the worker about once a minute. Each must be idempotent."""

from app.modules.decisions.service import close_expired
from app.modules.finance.service import daily_status_check
from app.workers.runner import SCHEDULED

SCHEDULED.extend([close_expired, daily_status_check])
