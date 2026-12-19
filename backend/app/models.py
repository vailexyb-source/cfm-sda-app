"""Imports every model module so Base.metadata is complete (used by Alembic and tests)."""

from app.core import models as core_models
from app.modules.assets import models as assets_models
from app.modules.attachments import models as attachments_models
from app.modules.auth import models as auth_models
from app.modules.banking import models as banking_models
from app.modules.baptisms import models as baptisms_models
from app.modules.budgets import models as budgets_models
from app.modules.church import models as church_models
from app.modules.departments import models as departments_models
from app.modules.expenditure import models as expenditure_models
from app.modules.finance_config import models as finance_config_models
from app.modules.imports import models as imports_models
from app.modules.leadership import models as leadership_models
from app.modules.members import models as members_models
from app.modules.notifications import models as notifications_models
from app.modules.periods import models as periods_models
from app.modules.receipts import models as receipts_models
from app.modules.transfers import models as transfers_models
from app.modules.users import models as users_models

__all__ = [
    "assets_models",
    "attachments_models",
    "auth_models",
    "banking_models",
    "baptisms_models",
    "budgets_models",
    "church_models",
    "core_models",
    "departments_models",
    "expenditure_models",
    "finance_config_models",
    "imports_models",
    "leadership_models",
    "members_models",
    "notifications_models",
    "periods_models",
    "receipts_models",
    "transfers_models",
    "users_models",
]
