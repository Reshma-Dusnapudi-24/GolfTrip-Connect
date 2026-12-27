import httpx

from app.core.config import settings


async def check_ollama_health():
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                f"{settings.OLLAMA_BASE_URL}/api/tags"
            )

            response.raise_for_status()

            data = response.json()

            models = [
                model["name"]
                for model in data.get("models", [])
            ]

            return {
                "connected": True,
                "configured_model": settings.OLLAMA_MODEL,
                "model_available": settings.OLLAMA_MODEL in models,
                "available_models": models,
            }

    except (httpx.HTTPError, ValueError, KeyError):
        return {
            "connected": False,
            "configured_model": settings.OLLAMA_MODEL,
            "model_available": False,
            "available_models": [],
            "message": "Unable to verify the Ollama service",
        }
