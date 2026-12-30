"""
DynPharma - Backend Server
A modular FastAPI application for pharmacy management.
PostgreSQL-only backend (MongoDB removed)
"""
from fastapi import FastAPI
from fastapi.responses import JSONResponse, Response
from sqlalchemy.exc import IntegrityError, OperationalError
from starlette.concurrency import run_in_threadpool
from starlette.middleware.cors import CORSMiddleware
import os
import logging

from config import CORS_ORIGINS
from database.config import SchemaNotUpdated, db_manager

# Import all routers
from routes.auth import router as auth_router
from routes.products import router as products_router
from routes.categories import router as categories_router
from routes.sales import router as sales_router
from routes.customers import router as customers_router
from routes.suppliers import router as suppliers_router
from routes.prescriptions import router as prescriptions_router
from routes.stock import router as stock_router
from routes.stock_lots import router as stock_lots_router
from routes.settings import router as settings_router
from routes.reports import router as reports_router
from routes.users import router as users_router
from routes.returns import router as returns_router
from routes.units import router as units_router
from routes.supplies import router as supplies_router
from routes.supplies_import import router as supplies_import_router
from routes.products_import import router as products_import_router
from routes.prices import router as prices_router
from routes.payment_methods import router as payment_methods_router
from routes.debts import router as debts_router
from routes.supplier_debts import router as supplier_debts_router
from routes.expenses import router as expenses_router
from routes.payroll import router as payroll_router
from routes.shifts import router as shifts_router
from routes.shift_schedules import router as shift_schedules_router
from routes.inventory import router as inventory_router
from routes.pending_sales import router as pending_sales_router
from routes.discounts import router as discounts_router
from routes.manual import router as manual_router
from routes.platform import router as platform_router
from routes.cloud_sync import router as cloud_sync_router
from routes.public_search import router as public_search_router
from routes.insurance import router as insurance_router
from routes.platform_subscriptions import router as platform_subscriptions_router, status_router as subscription_status_router
from services.cloud_sync import start_scheduler as start_cloud_sync_scheduler

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Create FastAPI application
app = FastAPI(
    title="DynPharma API",
    description="API for pharmacy management system",
    version="1.0.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

# Commerce relié à un serveur local : les actions autorisées de l'admin sur le cloud sont transmises au serveur local
@app.middleware("http")
async def relay_to_local_middleware(request, call_next):
    from services import remote_commands as rc
    path = request.url.path
    if not rc.is_relayable(request.method, path):
        return await call_next(request)
    import auth as _auth
    from database.directory import is_mirror_tenant
    # Session, compte, rôle et pages revérifiés avant toute transmission ; sinon la route répond elle-même par le refus
    payload = await run_in_threadpool(_auth.active_admin_from_token, request.headers.get("authorization", "")[7:], request.method, path)
    if not payload or not await run_in_threadpool(is_mirror_tenant, payload["tenant_id"]):
        return await call_next(request)
    slug = payload["tenant_id"]
    body = b"" if request.method == "DELETE" else await request.body()
    user = {k: payload.get(k) for k in ("sub", "tenant_id", "role", "employee_code", "email")}
    cmd_id = await run_in_threadpool(rc.enqueue, slug, request.method, path, request.url.query, body,
                                     request.headers.get("content-type", ""), user)
    result = await run_in_threadpool(rc.wait_result, cmd_id, slug)
    if result is None:
        return JSONResponse(status_code=202, content={"relay_pending": True, "command_id": cmd_id, "detail": await run_in_threadpool(rc.pending_detail, slug)})
    code = result["code"] or 500
    if request.method == "DELETE" and code < 400:
        # suppression confirmée par le serveur local : appliquée aussi à la copie cloud (la remontée ne porte pas les suppressions)
        request.state.relay_bypass = True
        try:
            await call_next(request)
        except Exception as e:
            logger.warning(f"Suppression sur la copie cloud {path}: {e}")
    return Response(content=result["body"] or "", status_code=code, media_type="application/json")


# Add CORS middleware (origines restreintes + domaines emergent pour la préversion/production)
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=CORS_ORIGINS,
    allow_origin_regex=r"https://.*\.emergentagent\.com|https://.*\.emergent\.host",
    allow_methods=["*"],
    allow_headers=["*"],
)

# En-têtes de sécurité HTTP
@app.middleware("http")
async def security_headers_middleware(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    return response

# Erreurs de concurrence BD (verrou, interblocage, contrainte d'unicité) → réponse 409 lisible au lieu d'un 500
@app.exception_handler(IntegrityError)
async def integrity_error_handler(request, exc):
    logger.warning(f"IntegrityError {request.url.path}: {str(exc.orig)[:200]}")
    msg = "Conflit de données : cette opération a déjà été enregistrée ou viole une contrainte d'unicité."
    if "uq_shift_active_user" in str(exc.orig):
        msg = "Vous avez déjà un shift ouvert"
    return JSONResponse(status_code=409, content={"detail": msg})

@app.exception_handler(OperationalError)
async def operational_error_handler(request, exc):
    logger.error(f"OperationalError {request.url.path}: {str(exc.orig)[:200]}")
    text = str(exc.orig).lower()
    if "deadlock" in text or "lock" in text or "serialize" in text or "could not serialize" in text:
        return JSONResponse(status_code=409, content={"detail": "Opération simultanée sur les mêmes données, veuillez réessayer."})
    return JSONResponse(status_code=503, content={"detail": "Base de données momentanément indisponible, veuillez réessayer."})

@app.exception_handler(SchemaNotUpdated)
async def schema_not_updated_handler(request, exc):
    return JSONResponse(status_code=503, headers={"Retry-After": "60"}, content={
        "maintenance": True,
        "detail": "La mise à jour de la base de données a échoué : l'accès est suspendu pour protéger les données. Contactez DynSoft."})

# Include all routers with /api prefix
app.include_router(auth_router, prefix="/api")
app.include_router(products_import_router, prefix="/api")
app.include_router(products_router, prefix="/api")
app.include_router(categories_router, prefix="/api")
app.include_router(sales_router, prefix="/api")
app.include_router(customers_router, prefix="/api")
app.include_router(suppliers_router, prefix="/api")
app.include_router(prescriptions_router, prefix="/api")
app.include_router(stock_router, prefix="/api")
app.include_router(stock_lots_router, prefix="/api")
app.include_router(settings_router, prefix="/api")
app.include_router(reports_router, prefix="/api")
app.include_router(users_router, prefix="/api")
app.include_router(returns_router, prefix="/api")
app.include_router(units_router, prefix="/api")
app.include_router(supplies_import_router, prefix="/api")
app.include_router(supplies_router, prefix="/api")
app.include_router(prices_router, prefix="/api")
app.include_router(payment_methods_router, prefix="/api")
app.include_router(debts_router, prefix="/api")
app.include_router(supplier_debts_router)
app.include_router(expenses_router, prefix="/api")
app.include_router(payroll_router, prefix="/api")
app.include_router(shifts_router, prefix="/api")
app.include_router(shift_schedules_router, prefix="/api")
app.include_router(inventory_router, prefix="/api")
app.include_router(pending_sales_router, prefix="/api")
app.include_router(discounts_router, prefix="/api")
app.include_router(manual_router, prefix="/api")
app.include_router(platform_router, prefix="/api")
app.include_router(cloud_sync_router, prefix="/api")
app.include_router(public_search_router, prefix="/api")
app.include_router(insurance_router, prefix="/api")
app.include_router(platform_subscriptions_router, prefix="/api")
app.include_router(subscription_status_router, prefix="/api")
from routes.setup import router as setup_router  # noqa: E402
app.include_router(setup_router, prefix="/api")


@app.on_event("startup")
async def startup_event():
    if os.environ.get("AUTO_MIGRATE", "true").lower() != "false":
        try:
            from scripts.migrate_db import migrate_all, failures
            db_manager.not_updated = set(failures(await run_in_threadpool(migrate_all)))
        except Exception as e:
            db_manager.not_updated = {"public"}
            logging.getLogger(__name__).error(f"Mise à jour de la base au démarrage en échec : {e}")
        if db_manager.not_updated:
            logging.getLogger(__name__).critical(f"ACCÈS SUSPENDU, base non mise à jour : {', '.join(sorted(db_manager.not_updated))}")
        if "public" in db_manager.not_updated:
            return  # ni synchronisation, ni sauvegarde automatique, ni tâche de fond sur une base dans un état inconnu
    start_cloud_sync_scheduler()
    from services.remote_commands import start_worker as start_remote_commands
    start_remote_commands()
    from services.local_backup import start_scheduler as start_backup_scheduler
    start_backup_scheduler()
    from services.local_https import start_renewal as start_https_renewal
    start_https_renewal()
    from services.two_factor import warn_admins_without_phone
    await run_in_threadpool(warn_admins_without_phone)

@app.on_event("shutdown")
async def shutdown_event():
    """Clean up resources on shutdown"""
    logger.info("Application shutting down")

@app.get("/")
async def root():
    """Root endpoint"""
    return {"message": "DynPharma API", "version": "1.0.0"}

@app.get("/health")
@app.get("/api/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy"}


_release_cache: dict = {"at": 0.0, "data": None}


@app.get("/api/version")
async def app_version():
    """Version affichée : dernière release GitHub (cache 10 min), sinon version applicative."""
    import time
    import requests
    from starlette.concurrency import run_in_threadpool
    repo = os.environ.get("GITHUB_REPO")
    now = time.time()
    if repo and (now - _release_cache["at"] > 600 or _release_cache["data"] is None):
        try:
            r = await run_in_threadpool(
                requests.get, f"https://api.github.com/repos/{repo}/releases/latest",
                headers={"Accept": "application/vnd.github+json"}, timeout=5,
            )
            if r.status_code == 200:
                d = r.json()
                _release_cache["data"] = {"tag": d.get("tag_name"), "name": d.get("name"), "published_at": d.get("published_at"),
                                          "url": d.get("html_url")}
            _release_cache["at"] = now
        except Exception:
            _release_cache["at"] = now
    return {"app_version": "1.0.0", "repo": repo, "release": _release_cache["data"]}
