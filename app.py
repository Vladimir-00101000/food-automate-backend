import sys

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from gunicorn.app.wsgiapp import run

from src.batches.router import (
    batch_router, batch_unit_router
)
from src.constants.router import constants_router
from src.customer.router import customer_router
from src.distribution_customer.router import distribution_customer_router
from src.incoming_control.router import (
    incoming_control_router, pallet_check_router
)
from src.inspections.router import (
    deviation_domains_router,
    deviations_router,
    inspections_router
)
from src.inventory.router import inventory_router
from src.invoices.router import invoice_router
from src.journal.router import journal_router
from src.loggers import (
    RequestLoggingMiddleware,
    setup_loggers
)
from src.orders.router import order_router
from src.plans.router import plan_router
from src.products.router import product_router
from src.supplies.router import supply_router
from src.tasks.router import task_router
from src.tasting_list.router import tasting_list_router
from src.techcards.router import (
    techcard_product_router, techcard_router
)
from src.users.router import (
    auth_router, role_router, sys_router, user_router
)
from src.workshops.router import workshop_router

app = FastAPI()

app.include_router(user_router)
app.include_router(journal_router)
app.include_router(workshop_router)
app.include_router(incoming_control_router)
app.include_router(pallet_check_router)
app.include_router(auth_router)
app.include_router(sys_router)
app.include_router(role_router)
app.include_router(techcard_router)
app.include_router(techcard_product_router)
app.include_router(product_router)
app.include_router(order_router)
app.include_router(task_router)
app.include_router(batch_router)
app.include_router(batch_unit_router)
app.include_router(supply_router)
app.include_router(plan_router)
app.include_router(constants_router)
app.include_router(tasting_list_router)
app.include_router(deviations_router)
app.include_router(deviation_domains_router)
app.include_router(inspections_router)
app.include_router(inventory_router)
app.include_router(invoice_router)
app.include_router(customer_router)
app.include_router(distribution_customer_router)

origins = [
    "https://foodideology.ndsolutions.ru",
    "http://foodideology.ndsolutions.ru:88",
    "http://localhost:3000",
    "http://127.0.0.1:3000"
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

request_logger, error_logger = setup_loggers()

app.add_middleware(
    RequestLoggingMiddleware,
    request_logger=request_logger,
    error_logger=error_logger
)

if __name__ == '__main__':
    sys.argv = [
        'gunicorn',
        'app:app',
        '--workers=4',
        '--worker-class=uvicorn.workers.UvicornWorker',
        '--bind=0.0.0.0:8000',
        '--timeout=660'
    ]
    run()
