from .auth import router as auth_router
from .user import router as user_router
from .comics import router as comics_router
from .chapters import router as chapters_router
from .library import router as library_router
from .faq import router as faq_router

__all__ = [
    "auth_router", "user_router", "comics_router",
    "chapters_router", "library_router", "faq_router"
]
