from fastapi import FastAPI

app = FastAPI(
    title="CliniLink User Authentication Service",
    version="0.1.0",
)


@app.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "healthy"}
