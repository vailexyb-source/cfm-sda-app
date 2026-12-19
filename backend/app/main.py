"""FastAPI application factory."""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request, Response

from app import models as all_models  # noqa: F401  (registers every table: all FKs resolve)
from app.core.audit import new_request_id
from app.core.config import get_settings
from app.core.database import get_engine
from app.core.errors import install_error_handlers
from app.modules.assets.router import assets_router, categories_router, disposals_router
from app.modules.audit_log.router import router as audit_router
from app.modules.auth.router import router as auth_router
from app.modules.banking.remittance_router import router as remittance_router
from app.modules.banking.router import router as banking_router
from app.modules.baptisms.router import events_router as baptism_events_router
from app.modules.baptisms.router import records_router as baptism_records_router
from app.modules.budgets.router import router as budgets_router
from app.modules.church.router import router as church_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.departments.router import router as departments_router
from app.modules.expenditure.router import router as expenditure_router
from app.modules.expenditure.voucher_router import router as voucher_router
from app.modules.finance_config.router import router as finance_config_router
from app.modules.imports.router import router as imports_router
from app.modules.leadership.router import router as leadership_router
from app.modules.members.router import router as members_router
from app.modules.notifications.router import router as notifications_router
from app.modules.periods.router import router as periods_router
from app.modules.receipts.router import router as receipts_router
from app.modules.reports.router import router as reports_router
from app.modules.transfers.router import router as transfers_router
from app.modules.users.router import router as users_router

API_PREFIX = "/api/v1"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await get_engine().dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    # OpenAPI docs are not public in production (System Design §2.3).
    docs_enabled = not settings.is_production

    app = FastAPI(
        title="CFM API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/api/docs" if docs_enabled else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if docs_enabled else None,
    )
    install_error_handlers(app)

    @app.middleware("http")
    async def request_id(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request.state.request_id = new_request_id()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        return response

    api = APIRouter(prefix=API_PREFIX)

    @api.get("/health", tags=["system"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    api.include_router(auth_router)
    api.include_router(users_router)
    api.include_router(audit_router)
    api.include_router(church_router)
    api.include_router(departments_router)
    api.include_router(leadership_router)
    api.include_router(members_router)
    api.include_router(transfers_router)
    api.include_router(baptism_events_router)
    api.include_router(baptism_records_router)
    api.include_router(categories_router)
    api.include_router(assets_router)
    api.include_router(disposals_router)
    api.include_router(finance_config_router)
    api.include_router(receipts_router)
    api.include_router(banking_router)
    api.include_router(remittance_router)
    api.include_router(budgets_router)
    api.include_router(reports_router)
    api.include_router(periods_router)
    api.include_router(expenditure_router)
    api.include_router(voucher_router)
    api.include_router(dashboard_router)
    api.include_router(notifications_router)
    api.include_router(imports_router)
    app.include_router(api)
    return app


app = create_app()
