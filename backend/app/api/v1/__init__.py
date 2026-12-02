from fastapi import APIRouter

from app.api.v1 import health
from app.modules.academics.router import router as academics_router
from app.modules.auth.router import router as auth_router
from app.modules.fees.router import router as fees_router
from app.modules.parents.router import guardian_router
from app.modules.parents.router import router as parents_router
from app.modules.payments.router import router as payments_router
from app.modules.public_site.router import content_router, public_router
from app.modules.reports.router import router as reports_router
from app.modules.school_features.router import router as school_features_router
from app.modules.students.router import router as students_router
from app.modules.users.router import router as users_router

router = APIRouter()
router.include_router(health.router)
router.include_router(auth_router)
router.include_router(users_router)
router.include_router(students_router)
router.include_router(parents_router)
router.include_router(guardian_router)
router.include_router(academics_router)
router.include_router(fees_router)
router.include_router(payments_router)
router.include_router(reports_router)
router.include_router(school_features_router)
router.include_router(public_router)
router.include_router(content_router)
