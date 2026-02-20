from .auth import router as auth_router
from .users import router as users_router
from .comics import router as comics_router
from .vip import router as vip_router
from .stats import router as stats_router
from .categories import router as categories_router
from .faq import router as faq_router
from .config import router as config_router
from .rbac import router as rbac_router

__all__ = [
    "auth_router", "users_router", "comics_router",
    "vip_router", "stats_router", "categories_router",
    "faq_router", "config_router", "rbac_router"
]
