import os
from pathlib import Path

from decouple import config
from fastapi import FastAPI, Response
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.account.routers import router as account_router
from app.ai.config import ai_settings
from app.ai.routers import router as ai_router
from app.cart.routers import router as cart_router
from app.db.config import async_session
from app.order.routers import router as order_router
from app.payment.routers import router as payment_router
from app.product.routers.category import router as category_router
from app.product.routers.product import router as product_router
from app.shipping.routers import router as shipping_router

MEDIA_DIR = Path(__file__).resolve().parent.parent / "media"
try:
    (MEDIA_DIR / "images").mkdir(parents=True, exist_ok=True)
except OSError:
    # Read-only serverless filesystem (Vercel); packaged SVG art remains readable
    pass

app = FastAPI(
    title="NexCart AI-Powered E-Commerce API",
    description="Production FastAPI storefront backend with Hybrid pgvector RAG, Gemini tool-calling copilot, guardrails, tracing, and evaluation.",
    version="2.0.0",
)

if MEDIA_DIR.exists():
    app.mount("/media", StaticFiles(directory=str(MEDIA_DIR)), name="media")

frontend_url = config("FRONTEND_URL", default="http://localhost:3000").rstrip("/")
allowed_origins = {
    frontend_url,
    "http://localhost:3000",
    "http://127.0.0.1:3000",
}
vercel_url = os.getenv("VERCEL_URL", "").strip()
if vercel_url:
    allowed_origins.add(f"https://{vercel_url.rstrip('/')}")
vercel_prod_url = os.getenv("VERCEL_PROJECT_PRODUCTION_URL", "").strip()
if vercel_prod_url:
    allowed_origins.add(f"https://{vercel_prod_url.rstrip('/')}")

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(allowed_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


@app.get("/")
def root():
    return {
        "message": "Welcome to the NexCart AI E-Commerce API",
        "docs": "/docs",
        "ai_endpoints": "/api/ai/health",
    }


app.include_router(account_router, prefix="/api/account", tags=["Account"])
app.include_router(product_router, prefix="/api/products", tags=["Products"])
app.include_router(category_router, prefix="/api/products-category", tags=["Product Categories"])
app.include_router(cart_router, prefix="/api/carts", tags=["Carts"])
app.include_router(shipping_router, prefix="/api/shippings", tags=["Shippings"])
app.include_router(order_router, prefix="/api/orders", tags=["Orders"])
app.include_router(payment_router, prefix="/api/payments", tags=["Payments"])
app.include_router(ai_router, prefix="/api/ai", tags=["AI Assistant & LLMOps"])


@app.get("/health", tags=["Health"], summary="Health Check")
async def health():
    db_ok = False
    pgvector_version = None
    try:
        async with async_session() as session:
            await session.execute(text("SELECT 1"))
            db_ok = True
            res = await session.execute(
                text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
            )
            pgvector_version = res.scalar_one_or_none()
    except Exception:
        db_ok = False

    return JSONResponse(
        status_code=200 if db_ok else 503,
        content={
            "status": "healthy" if db_ok else "degraded",
            "service": "nexcart-ecommerce-ai-backend",
            "database": "connected" if db_ok else "unreachable",
            "pgvector": pgvector_version or "not_installed",
            "gemini_configured": bool(ai_settings.gemini_api_key),
        },
    )


@app.head("/health", include_in_schema=False)
async def health_head():
    return Response(status_code=200)
