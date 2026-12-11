from fastapi import APIRouter
from domain import class_routes, stock_routes, survey_routes

router = APIRouter()
router.include_router(survey_routes.router)
router.include_router(stock_routes.router)
router.include_router(class_routes.router)
