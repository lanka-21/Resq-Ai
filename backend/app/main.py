from backend.app.rag.landslide.api.rag_routes import router as rag_router
# ...
from backend.app.api.shelter.shelter_routes import router as shelter_router

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# These are the routers
from backend.app.api.earthquake_routes import router as earthquake_router
from backend.app.api.landslide.landslide_routes import router as landslide_router # <-- MAKE SURE THIS IS HERE
from backend.app.api.landslide.disaster_assessment_routes import router as disaster_router # <-- YOUR NEW ONE
from backend.app.api.gis_routes import router as gis_router
from backend.app.api.digital_twin_routes import router as digital_twin_router

from backend.app.services.earthquake_scheduler import (
    start_earthquake_scheduler,
    stop_earthquake_scheduler,
)

from backend.app.api.hospital.osm_routes import router as osm_hospital_router
# ...

from backend.app.ai_featured_routing.routes import router as ai_routing_router



from backend.app.api.hospital.hospital_routes import router as hospital_router


from backend.app.api.shivamogga.shivamogga_routes import router as shivamogga_router


from backend.app.api.shivamogga.shivamogga_route_routes import router as shivamogga_route_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Start background earthquake synchronization
    start_earthquake_scheduler()

    yield

    # Stop scheduler when backend shuts down
    stop_earthquake_scheduler()


app = FastAPI(
    title="ResQAI Backend",
    description="Earthquake Disaster Response and Resource Intelligence",
    version="1.0.0",
    lifespan=lifespan,
)

# Allow the local frontend development servers to call the API.
# Allow the local frontend development servers to call the API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5500",
        "http://localhost:5500",
        "http://127.0.0.1:5501",
        "http://localhost:5501",
        "http://127.0.0.1:3000",
        "http://localhost:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"], # <-- ALLOW ALL METHODS (GET, POST, PATCH, DELETE)
    allow_headers=["*"],
)

app.include_router(earthquake_router)
app.include_router(disaster_router)
app.include_router(gis_router)
app.include_router(digital_twin_router)
app.include_router(landslide_router) # <-- ADD THIS LINE
app.include_router(rag_router)
app.include_router(osm_hospital_router)
app.include_router(shelter_router)


app.include_router(ai_routing_router)


# ... (inside app setup)
app.include_router(hospital_router)

app.include_router(shivamogga_router)

app.include_router(shivamogga_route_router)

@app.get("/api/v1/health")
def health_check():
    return {
        "status": "healthy",
        "project": "ResQAI",
        "modules": ["earthquake", "landslide"], # <-- UPDATED THIS
    }

