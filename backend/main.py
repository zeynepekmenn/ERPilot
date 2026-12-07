import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.api.auth import router as auth_router
from backend.api.alerts import router as alerts_router
from backend.api.audit import router as audit_router
from backend.api.agent_executions import (
    router as agent_executions_router,
)
from backend.api.agent_messages import (
    router as agent_messages_router,
)
from backend.api.decision_logs import router as decision_logs_router
from backend.api.demand_spike_approvals import (
    router as demand_spike_approvals_router,
)
from backend.api.erp_actions import router as erp_actions_router
from backend.api.health import router as health_router
from backend.api.inventory import router as inventory_router
from backend.api.master_data import router as master_data_router
from backend.api.operations import router as operations_router
from backend.api.purchase_orders import router as purchase_orders_router
from backend.api.price_anomaly_approvals import (
    router as price_anomaly_approvals_router,
)
from backend.api.rule_engine import router as rule_engine_router
from backend.api.sales_orders import router as sales_orders_router
from backend.api.supplier_events import router as supplier_events_router
from backend.api.supplier_delay_approvals import (
    router as supplier_delay_approvals_router,
)
from backend.config import settings
from backend.auth import SessionAuthMiddleware
from backend.database.create_tables import create_tables
from backend.mail_listener.mail_listener import (
    email_listener_is_configured,
    read_unread_emails,
)
from backend.rule_engine.rule_engine import run_all_rules


async def _mail_poll_loop() -> None:
    interval = max(int(settings.mail_poll_seconds), 10)
    while True:
        await asyncio.to_thread(read_unread_emails)
        await asyncio.sleep(interval)


async def _rule_poll_loop() -> None:
    interval_seconds = max(int(settings.rule_poll_minutes), 1) * 60
    while True:
        try:
            await asyncio.to_thread(
                run_all_rules,
                trigger_source="BackgroundScheduler",
                rule_types={"DemandSpike"},
            )
        except Exception as exc:  # Keep the API alive and retry next cycle.
            print(f"Background rule scan failed: {exc}")
        await asyncio.sleep(interval_seconds)


@asynccontextmanager
async def lifespan(_: FastAPI):
    mail_task = None
    rule_task = None
    # Safe and idempotent for both SQL Server and SQLite. New operational
    # tables are available before the first overview or mailbox request.
    await asyncio.to_thread(create_tables)
    if settings.mail_poll_enabled and email_listener_is_configured():
        mail_task = asyncio.create_task(_mail_poll_loop())
    if settings.rule_poll_enabled:
        rule_task = asyncio.create_task(_rule_poll_loop())
    try:
        yield
    finally:
        if mail_task is not None:
            mail_task.cancel()
            try:
                await mail_task
            except asyncio.CancelledError:
                pass
        if rule_task is not None:
            rule_task.cancel()
            try:
                await rule_task
            except asyncio.CancelledError:
                pass

app = FastAPI(
    title="ERPilot Agent API",
    version=settings.app_version,
    lifespan=lifespan,
)

app.add_middleware(SessionAuthMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(health_router)
app.include_router(alerts_router)
app.include_router(rule_engine_router)
app.include_router(decision_logs_router)
app.include_router(agent_executions_router)
app.include_router(agent_messages_router)
app.include_router(erp_actions_router)
app.include_router(purchase_orders_router)
app.include_router(master_data_router)
app.include_router(operations_router)
app.include_router(inventory_router)
app.include_router(sales_orders_router)
app.include_router(supplier_events_router)
app.include_router(supplier_delay_approvals_router)
app.include_router(price_anomaly_approvals_router)
app.include_router(demand_spike_approvals_router)
app.include_router(audit_router)

# Production/Azure: serve the Vite build from the same origin as the API.
# API routers are registered first, so their paths keep their existing logic.
frontend_dist = Path(__file__).resolve().parents[1] / "frontend" / "dist"
if frontend_dist.joinpath("index.html").is_file():
    app.mount(
        "/",
        StaticFiles(directory=str(frontend_dist), html=True),
        name="frontend",
    )
