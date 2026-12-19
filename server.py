from __future__ import annotations

import logging
import mimetypes
import re
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from engine.runtime import RESOURCES, Problem
from engine.settings import Operation
from engine.workspace import Workspace


def create_app(work: Workspace):
    # Windows registry associations can map .js to text/plain. Serve deterministic browser types.
    for ext, mime in {".js":"text/javascript",".css":"text/css",".html":"text/html",
                      ".png":"image/png",".wav":"audio/wav"}.items():
        mimetypes.add_type(mime,ext)
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=["127.0.0.1","localhost"])

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        if request.method == "POST":
            origin = request.headers.get("origin")
            if request.headers.get("x-workbench") != "desktop" or (origin and origin != str(request.base_url).rstrip("/")):
                return JSONResponse({"error":"Local requests only"},status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; media-src 'self' blob:; connect-src 'self'; "
            "object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
        )
        return response

    @app.exception_handler(Problem)
    async def problem(request, exc):
        return JSONResponse(exc.public(),status_code=422)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        field = ".".join(map(str,exc.errors()[0]["loc"][1:]))
        return JSONResponse(Problem("请检查参数范围","Check the parameter range",field).public(),status_code=422)

    @app.exception_handler(Exception)
    async def failure(request, exc):
        logging.exception("Processing error")
        error = Problem("处理失败，请检查文件及目录权限","Processing failed. Check the files and folder permissions.",str(exc)[:280])
        return JSONResponse(error.public(),status_code=500)

    @app.get("/api/health")
    def health():
        return {"ready":not work.tools.stopping.is_set()}

    @app.get("/api/state")
    def state():
        return work.state()

    @app.get("/api/thumbnail/{uid}/{index}")
    def thumbnail(uid: str, index: int):
        return Response(work.thumbnail(uid,index),media_type="image/png")

    @app.post("/api/demo")
    def demo():
        directory = work.load_samples(True)
        return dict(**work.state(),directory=directory)

    @app.post("/api/language/{language}")
    def language(language: Literal["zh","en"]):
        return work.preferences(language=language)

    @app.post("/api/preview")
    def preview(job: Operation):
        return work.execute(job,True)

    @app.post("/api/export")
    def export(job: Operation):
        return work.execute(job,False)

    @app.get("/media/{ticket}/{name}")
    def media(ticket: str, name: str):
        if re.fullmatch(r"[a-f0-9]{12,16}",ticket) and re.fullmatch(r"[$a-zA-Z0-9_-]+\.(png|wav)",name):
            path = work.session/ticket/name
            if path.is_file():
                return FileResponse(path)
        return JSONResponse({"error":"Preview expired"},status_code=404)

    app.mount("/",StaticFiles(directory=RESOURCES/"web",html=True),name="web")
    return app
