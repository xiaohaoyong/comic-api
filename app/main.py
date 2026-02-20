from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .config import get_settings
from .database import engine, Base
from .api.v1 import (
    auth_router, user_router, comics_router,
    chapters_router, library_router, faq_router
)
from .api.admin import (
    auth_router as admin_auth_router,
    users_router as admin_users_router,
    comics_router as admin_comics_router,
    vip_router as admin_vip_router,
    stats_router as admin_stats_router,
    categories_router as admin_categories_router,
    faq_router as admin_faq_router,
    config_router as admin_config_router,
    rbac_router as admin_rbac_router
)

settings = get_settings()

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title=settings.APP_NAME,
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix="/api/v1")
app.include_router(user_router, prefix="/api/v1")
app.include_router(comics_router, prefix="/api/v1")
app.include_router(chapters_router, prefix="/api/v1")
app.include_router(library_router, prefix="/api/v1")
app.include_router(faq_router, prefix="/api/v1")

admin_prefix = f"/api/{settings.ADMIN_API_PREFIX}"
app.include_router(admin_auth_router, prefix=admin_prefix)
app.include_router(admin_users_router, prefix=admin_prefix)
app.include_router(admin_comics_router, prefix=admin_prefix)
app.include_router(admin_vip_router, prefix=admin_prefix)
app.include_router(admin_stats_router, prefix=admin_prefix)
app.include_router(admin_categories_router, prefix=admin_prefix)
app.include_router(admin_faq_router, prefix=admin_prefix)
app.include_router(admin_config_router, prefix=admin_prefix)
app.include_router(admin_rbac_router, prefix=admin_prefix)


@app.get("/")
def root():
    return {"message": "Comic API", "version": "1.0.0"}


@app.get("/health")
def health_check():
    return {"status": "healthy"}
