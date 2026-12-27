from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:

    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={
            "detail": "Request validation failed.",
            # Field and message only: echoing input could put private data in logs or screens.
            "errors": [
                {
                    "field": ".".join(str(part) for part in error["loc"][1:]),
                    "message": error["msg"].removeprefix("Value error, "),
                }
                for error in exc.errors()
            ],
        },
    )


def register_exception_handlers(app: FastAPI) -> None:

    app.add_exception_handler(
        RequestValidationError,
        validation_exception_handler,
    )
