from fastapi import FastAPI
from app.config import get_config
from app.routes import instances, ws
from app.services.instance_manager import InstanceManager


def create_app(instance_manager=None, config=None) -> FastAPI:
    app = FastAPI(title="Spine Web API", version="2.0.0")
    if config is None:
        config = get_config()
    if instance_manager is None:
        instance_manager = InstanceManager(config=config)
        instance_manager.discover()
    instances.init(instance_manager, config)
    ws.init(instance_manager)
    app.include_router(instances.router)
    app.include_router(ws.router)
    return app
