from fastapi import APIRouter

from domain.order_routes import orders, runs
from domain.stock_routes import stock, substitution
from domain.weight_routes import router as weight_trials

router = APIRouter()
for boundary in (stock, substitution, orders, runs, weight_trials):
    router.include_router(boundary)
