"""Reports and PDF/Excel/CSV export endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.farm import Farm, Plant
from app.models.user import User
from app.reports.exporter import export_report_csv, export_report_excel, export_report_pdf
from app.schemas.report import ReportSummaryResponse
from app.services.report_service import build_farm_report

router = APIRouter(prefix="/reports", tags=["Reports"])


def _resolve_farm(db: Session, user_id: int, farm_id: Optional[int]) -> Farm:
    query = db.query(Farm).filter(Farm.user_id == user_id)
    farm = query.filter(Farm.id == farm_id).first() if farm_id is not None else query.order_by(Farm.id.asc()).first()
    if not farm:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No farm found for report generation.")
    return farm


@router.get("/daily", response_model=ReportSummaryResponse)
def daily_report(
    farm_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReportSummaryResponse:
    farm = _resolve_farm(db, current_user.id, farm_id)
    return ReportSummaryResponse(**build_farm_report(db, farm=farm, report_type="daily"))


@router.get("/weekly", response_model=ReportSummaryResponse)
def weekly_report(
    farm_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReportSummaryResponse:
    farm = _resolve_farm(db, current_user.id, farm_id)
    return ReportSummaryResponse(**build_farm_report(db, farm=farm, report_type="weekly"))


@router.get("/monthly", response_model=ReportSummaryResponse)
def monthly_report(
    farm_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReportSummaryResponse:
    farm = _resolve_farm(db, current_user.id, farm_id)
    return ReportSummaryResponse(**build_farm_report(db, farm=farm, report_type="monthly"))


@router.get("/plants/{plant_id}")
def plant_report(
    plant_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    from app.api.routes.farms import get_plant_history

    plant = db.query(Plant).join(Farm).filter(Plant.id == plant_id, Farm.user_id == current_user.id).first()
    if not plant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plant not found.")
    history = get_plant_history(plant_id=plant_id, current_user=current_user, db=db)
    unusual = [
        r for r in history["moisture_history"] if r["status"] in ("low", "critical", "high")
    ]
    return {**history, "unusual_events": unusual}


@router.get("/export/pdf")
def export_pdf(
    report_type: str = Query(default="daily", pattern="^(daily|weekly|monthly)$"),
    farm_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    farm = _resolve_farm(db, current_user.id, farm_id)
    report = build_farm_report(db, farm=farm, report_type=report_type)
    pdf_bytes = export_report_pdf(report)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="smartfarm_{report_type}_report.pdf"'},
    )


@router.get("/export/excel")
def export_excel(
    report_type: str = Query(default="daily", pattern="^(daily|weekly|monthly)$"),
    farm_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    farm = _resolve_farm(db, current_user.id, farm_id)
    report = build_farm_report(db, farm=farm, report_type=report_type)
    xlsx_bytes = export_report_excel(report)
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="smartfarm_{report_type}_report.xlsx"'},
    )


@router.get("/export/csv")
def export_csv(
    report_type: str = Query(default="daily", pattern="^(daily|weekly|monthly)$"),
    farm_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    farm = _resolve_farm(db, current_user.id, farm_id)
    report = build_farm_report(db, farm=farm, report_type=report_type)
    csv_bytes = export_report_csv(report)
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="smartfarm_{report_type}_report.csv"'},
    )
