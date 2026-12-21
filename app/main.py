import os
from fastapi import FastAPI, HTTPException

app = FastAPI()

@app.get("/")
def home():
    return {"version": os.getenv("APP_VERSION", "dev")}

@app.get("/health")
def health():
    return {"status": "ok"}

@app.get("/ready")
def ready():
    if os.getenv("FAIL_READY") == "1":
        raise HTTPException(status_code=503, detail="not ready")
    return {"status": "ready"}
