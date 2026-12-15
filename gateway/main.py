import os

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

app = FastAPI(title="API Gateway")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

PRODUCT_SERVICE_URL = os.getenv("PRODUCT_SERVICE_URL", "http://localhost:8001")
ORDER_SERVICE_URL = os.getenv("ORDER_SERVICE_URL", "http://localhost:8002")


async def proxy(request: Request, target_url: str) -> Response:
    """Пересылает запрос в целевой сервис и возвращает его ответ как есть."""
    url = f"{target_url}{request.url.path}"
    if request.url.query:
        url += f"?{request.url.query}"

    body = await request.body()
    headers = {k: v for k, v in request.headers.items() if k.lower() != "host"}

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.request(
                method=request.method,
                url=url,
                content=body,
                headers=headers,
            )
    except httpx.RequestError as err:
        raise HTTPException(status_code=503, detail=f"Сервис недоступен: {target_url}") from err

    return Response(
        content=resp.content,
        status_code=resp.status_code,
        headers={
            k: v
            for k, v in resp.headers.items()
            if k.lower() not in ("content-length", "transfer-encoding")
        },
        media_type=resp.headers.get("content-type"),
    )


@app.api_route("/api/products{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
async def products_proxy(path: str, request: Request):
    # /api/products -> /products, /api/products/1 -> /products/1
    request.scope["path"] = f"/products{path}"
    return await proxy(request, PRODUCT_SERVICE_URL)


@app.api_route("/api/orders{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
async def orders_proxy(path: str, request: Request):
    request.scope["path"] = f"/orders{path}"
    return await proxy(request, ORDER_SERVICE_URL)


@app.get("/health")
def health():
    return {"status": "ok"}
