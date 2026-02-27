from fastapi import APIRouter
from fastapi.responses import FileResponse

router = APIRouter()


@router.get("/")
def index():
    return FileResponse("static/index.html")


@router.get("/brief/{brief_id}")
def brief_page(brief_id: int):
    return FileResponse("static/brief.html")
