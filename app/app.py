"""FastAPI entry point for Maintenance Control Tower."""

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from server.db import db
from server.routes import assets, health, alerts, chat, plans, floor_map


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifecycle."""
    print("[APP] Starting Maintenance Control Tower...")
    await db.get_pool()
    if not db.is_demo_mode:
        await db.start_refresh_loop()
        print("[APP] Lakebase connected, token refresh loop started")
    else:
        print("[APP] Running in demo mode (no Lakebase)")
    yield
    print("[APP] Shutting down...")
    await db.stop()


app = FastAPI(
    title="Maintenance Control Tower",
    description="Factory floor predictive maintenance dashboard",
    version="1.0.0",
    lifespan=lifespan,
)

# Include API routers
app.include_router(assets.router)
app.include_router(health.router)
app.include_router(alerts.router)
app.include_router(chat.router)
app.include_router(plans.router)
app.include_router(floor_map.router)


# Health check
@app.get("/api/health")
async def health_check():
    return {
        "status": "healthy",
        "demo_mode": db.is_demo_mode,
    }


# Serve React frontend
frontend_dist = Path(__file__).parent / "frontend" / "dist"

if frontend_dist.exists():
    # Mount static assets (JS, CSS, images)
    assets_dir = frontend_dist / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="static-assets")

    # Serve favicon and other root static files
    @app.get("/favicon.ico")
    async def favicon():
        fav = frontend_dist / "favicon.ico"
        if fav.exists():
            return FileResponse(str(fav))
        return FileResponse(str(frontend_dist / "index.html"))

    # SPA fallback - serve index.html for all non-API routes
    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        # Don't catch API routes
        if full_path.startswith("api/"):
            return {"error": "Not found"}, 404
        # Check if it's a static file
        file_path = frontend_dist / full_path
        if file_path.is_file():
            return FileResponse(str(file_path))
        return FileResponse(str(frontend_dist / "index.html"))


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
