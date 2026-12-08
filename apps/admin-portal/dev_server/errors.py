from fastapi import Request
from fastapi.responses import JSONResponse


class ApiError(Exception):
    """Errors use {code, message}; 401 auth, 403 permission, 404 missing, 409 state conflict, 422 invalid input."""

    def __init__(self, status, code, message, detail=None):
        self.status, self.code, self.message, self.detail = status, code, message, detail


async def handler(_request: Request, exc: ApiError):
    body = {'code': exc.code, 'message': exc.message}
    if exc.detail is not None:
        body['detail'] = exc.detail
    return JSONResponse(body, status_code=exc.status)
