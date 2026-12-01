from fastapi import APIRouter, status
from fastapi.responses import RedirectResponse

from avvik_banenor.auth import CurrentUser

router = APIRouter(tags=["pages"])


@router.get("/")
def index(user: CurrentUser):
    """The avvik list is the home page. Login is checked first (-> /login?next=/)."""
    return RedirectResponse("/avvik", status_code=status.HTTP_303_SEE_OTHER)
