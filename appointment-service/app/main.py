from fastapi import FastAPI

app = FastAPI(
    title="CliniLink Appointment Service",
    description="Manages patient appointments",
    version="1.0.0",
)


@app.get("/")
def root():
    return {
        "message": "CliniLink Appointment Service is running"
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}