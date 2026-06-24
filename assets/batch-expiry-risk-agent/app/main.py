"""
Batch Expiry Risk Agent -- CF entry point.
Sets up telemetry, A2A server, and CF HTTP routes (/health, /run, /reports/...).

Dual-mode: runs on both Cloud Foundry and Joule/Kyma.
On Joule (JOULE_RUNTIME=1): sap_cloud_sdk telemetry is active.
On CF (JOULE_RUNTIME unset): telemetry block is skipped cleanly.
"""
import os

# JOULE RUNTIME GATE: sap_cloud_sdk telemetry must be the very first thing on Joule.
# On CF, JOULE_RUNTIME is unset and this block is skipped entirely.
if os.environ.get("JOULE_RUNTIME"):
    from sap_cloud_sdk.aicore import set_aicore_config
    from sap_cloud_sdk.core.telemetry import auto_instrument
    set_aicore_config()
    auto_instrument()

import logging

import uvicorn
from a2a.server.apps import A2AStarletteApplication
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import AgentCapabilities, AgentCard, AgentSkill
from opentelemetry.instrumentation.starlette import StarletteInstrumentor
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from agent_executor import AgentExecutor

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "5000"))


async def health_endpoint(request: Request) -> JSONResponse:
    """CF health probe -- liveness and readiness."""
    return JSONResponse({"status": "ok", "service": "batch-expiry-risk-agent"})


async def run_endpoint(request: Request) -> JSONResponse:
    """POST /run -- trigger a batch expiry risk scan."""
    from scan_pipeline import run_scan

    try:
        body = await request.json()
    except Exception:
        body = {}

    triggered_by = body.get("triggered_by", "scheduler")

    try:
        report = await run_scan(triggered_by=triggered_by)
        return JSONResponse({
            "run_id": report.run_id,
            "status": report.status,
            "timestamp": report.timestamp.isoformat(),
            "total_batches_scanned": report.total_batches_scanned,
            "total_at_risk": report.total_at_risk,
            "total_financial_exposure": report.total_financial_exposure,
            "currency": report.currency,
            "exceptions_count": len(report.exceptions),
        })
    except Exception as exc:
        logger.exception("Scan run failed")
        return JSONResponse({"status": "failed", "reason": str(exc)}, status_code=500)


async def latest_report_endpoint(request: Request) -> JSONResponse:
    """GET /reports/latest -- return the latest completed run report."""
    from report_store import get_latest_report
    report = get_latest_report()
    if not report:
        return JSONResponse({"status": "no_reports"}, status_code=404)
    return JSONResponse(report)


async def list_reports_endpoint(request: Request) -> JSONResponse:
    """GET /reports -- list recent run summaries."""
    from report_store import list_run_summaries
    summaries = list_run_summaries(limit=20)
    return JSONResponse([
        {
            "run_id": s.run_id,
            "timestamp": s.timestamp.isoformat(),
            "status": s.status,
            "total_batches_scanned": s.total_batches_scanned,
            "total_at_risk": s.total_at_risk,
            "total_financial_exposure": s.total_financial_exposure,
            "currency": s.currency,
            "triggered_by": s.triggered_by,
        }
        for s in summaries
    ])


async def get_report_endpoint(request: Request) -> JSONResponse:
    """GET /reports/{run_id} -- return a specific run report."""
    from report_store import get_report_by_id
    run_id = request.path_params.get("run_id", "")
    report = get_report_by_id(run_id)
    if not report:
        return JSONResponse({"status": "not_found"}, status_code=404)
    return JSONResponse(report)


def build_app():
    """Build and return the Starlette application."""
    skill = AgentSkill(
        id="batch-expiry-risk-agent",
        name="batch-expiry-risk-agent",
        description=(
            "A proactive batch expiry risk management agent that scans SAP EWM batch "
            "records and SAP IBP demand forecasts to identify at-risk inventory, "
            "scores and prioritises batches, and recommends concrete actions to prevent write-offs."
        ),
        tags=["batch", "expiry", "risk", "ewm", "ibp", "warehouse"],
        examples=[
            "Run a batch expiry risk scan for all plants",
            "What batches are expiring in the next 30 days?",
        ],
    )
    agent_card = AgentCard(
        name="Batch Expiry Risk Agent",
        description=(
            "A proactive batch expiry risk management agent that scans SAP EWM batch "
            "records and SAP IBP demand forecasts to identify at-risk inventory, "
            "scores and prioritises batches, and recommends concrete actions to prevent write-offs."
        ),
        url=os.environ.get("AGENT_PUBLIC_URL", f"http://{HOST}:{PORT}/"),
        version="1.0.0",
        default_input_modes=["text", "text/plain"],
        default_output_modes=["text", "text/plain"],
        capabilities=AgentCapabilities(streaming=True, push_notifications=False),
        skills=[skill],
    )

    server = A2AStarletteApplication(
        agent_card=agent_card,
        http_handler=DefaultRequestHandler(
            agent_executor=AgentExecutor(),
            task_store=InMemoryTaskStore(),
        ),
    )
    app = server.build()

    app.routes.extend([
        Route("/health", health_endpoint, methods=["GET"]),
        Route("/run", run_endpoint, methods=["POST"]),
        Route("/reports", list_reports_endpoint, methods=["GET"]),
        Route("/reports/latest", latest_report_endpoint, methods=["GET"]),
        Route("/reports/{run_id}", get_report_endpoint, methods=["GET"]),
    ])

    StarletteInstrumentor().instrument_app(app)
    return app


# gunicorn / uvicorn expect this at module level
application = build_app()

if __name__ == "__main__":
    logger.info("Starting Batch Expiry Risk Agent at http://%s:%d", HOST, PORT)
    uvicorn.run(application, host=HOST, port=PORT)
