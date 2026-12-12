
from fastapi import FastAPI

# Create FastAPI application
app = FastAPI(
    title="Smart Traffic Prediction API",
    description="Backend API for real-time traffic monitoring and prediction",
    version="1.0.0"
)


# Home endpoint
@app.get("/")
def home():
    return {
        "message": "Smart Traffic Prediction API is running successfully!",
        "status": "Online"
    }


# Health check endpoint
@app.get("/health")
def health_check():
    return {
        "status": "Healthy",
        "application": "Smart Traffic Prediction"
    }
