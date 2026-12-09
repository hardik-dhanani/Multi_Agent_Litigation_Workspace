from fastapi import FastAPI

from app.api.routes import router

app = FastAPI(title="Multi-Agent Litigation Preparation Workspace")
app.include_router(router)
