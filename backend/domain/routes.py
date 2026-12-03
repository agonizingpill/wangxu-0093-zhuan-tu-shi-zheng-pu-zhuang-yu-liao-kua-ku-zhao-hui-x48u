from fastapi import APIRouter

from domain.order_routes import orders, runs
from domain.stock_routes import stock, substitution

router = APIRouter()
for boundary in (stock, substitution, orders, runs):
    router.include_router(boundary)
