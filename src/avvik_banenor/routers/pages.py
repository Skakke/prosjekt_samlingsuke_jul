from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from avvik_banenor.templating import templates

router = APIRouter(tags=["pages"])


@router.get("/", response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse(
        request, "index.html", {"title": "Avvik Bane NOR"}
    )
