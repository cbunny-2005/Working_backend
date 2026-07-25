from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers.quotations import router as quotations_router

app = FastAPI(title="Quotations API")

app.add_middleware(
    CORSMiddleware,
    # Dev: allow any origin so the web page works whether it's opened via
    # localhost, the Mac's LAN IP (phone), or the simulator. No credentials used.
    allow_origin_regex=".*",
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(quotations_router)
