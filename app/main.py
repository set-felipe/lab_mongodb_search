from fastapi import FastAPI

from app.api.routes.agentic_search import router as agentic_search_router
from app.api.routes.chat import router as chat_router
from app.api.routes.editais import router as editais_router
from app.api.routes.health import router as health_router


def create_app() -> FastAPI:
    app = FastAPI(title="Webscraping API")
    app.include_router(health_router)
    app.include_router(editais_router)
    app.include_router(agentic_search_router)
    app.include_router(chat_router)
    return app


app = create_app()
