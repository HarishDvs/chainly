"""HTML page routes: / loads index.html, /agent1 loads agent1.html, and so on."""
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

FRONTEND = Path(__file__).resolve().parent.parent.parent / "frontend"
PAGES = {"/": "index.html", "/agent1": "agent1.html", "/agent2": "agent2.html",
         "/agent3": "agent3.html", "/fleet": "fleet.html"}

router = APIRouter(include_in_schema=False)


def _page_route(filename: str):
    def serve():
        page = FRONTEND / filename
        if not page.exists():
            raise HTTPException(status_code=404, detail="Page not found")
        return FileResponse(str(page))
    return serve


for _path, _file in PAGES.items():
    router.add_api_route(_path, _page_route(_file), methods=["GET"])
