import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload
from app.auth import get_current_user, require_roles
from app.database import get_db
from app.models import JobLog, JobStatus, JobTicket, User, UserRole
from app.pdf_receipt import generate_job_receipt_pdf
from app.schemas import JobAssign, JobCreate, JobOut, JobStatusUpdate

router = APIRouter(prefix="/jobs", tags=["Repair Jobs"])

TERMINAL_STATUSES = {JobStatus.DELIVERED, JobStatus.CANCELLED}

# In-Memory PDF Generation (reportlab + StreamingResponse)
# Instead of saving temporary .pdf files onto your server's hard drive 
# (which wastes disk space and causes cleanup headaches), generate_job_receipt_pdf() 
# draws the receipt directly into RAM (BytesIO) and streams those raw PDF bytes straight to the browser 
# with Content-Type: application/pdf.
# It enforces the exact same RBAC rules as GET /jobs/{id}, so nobody can download another customer's 
# receipt.

class PaginationParams:
    def __init__(
        self,
        search: str | None = Query(default=None, description="Search ticket code, device, or serial"),
        skip: int = Query(default=0, ge=0),
        limit: int = Query(default=20, ge=1, le=100),
    ):
        self.search = search
        self.skip = skip
        self.limit = limit

def _generate_ticket_code() -> str:
    return f"JOB-{uuid.uuid4().hex[:6].upper()}"

@router.post("", response_model=JobOut, status_code=status.HTTP_201_CREATED)
def create_job(
    payload: JobCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role == UserRole.CLIENT:
        target_client_id = current_user.id
    elif current_user.role == UserRole.ADMIN:
        target_client_id = payload.client_id or current_user.id
        client_exists = db.query(User).filter(User.id == target_client_id).first()
        if not client_exists:
            raise HTTPException(status_code=404, detail="Client user not found")
    else:
        raise HTTPException(status_code=403, detail="Technicians cannot create new intake tickets")

    job = JobTicket(
        ticket_code=_generate_ticket_code(),
        device_name=payload.device_name,
        serial_number=payload.serial_number,
        issue_description=payload.issue_description,
        estimated_cost_ugx=payload.estimated_cost_ugx,
        deposit_paid_ugx=payload.deposit_paid_ugx,
        status=JobStatus.RECEIVED,
        client_id=target_client_id,
    )
    db.add(job)
    db.flush()

    initial_log = JobLog(
        job_id=job.id,
        changed_by_id=current_user.id,
        old_status=None,
        new_status=JobStatus.RECEIVED,
        note="Ticket created and device received",
    )
    db.add(initial_log)
    db.commit()
    db.refresh(job)
    return job

@router.get("", response_model=list[JobOut])
def list_jobs(
    status_filter: JobStatus | None = None,
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(JobTicket).options(joinedload(JobTicket.logs))

    if current_user.role == UserRole.CLIENT:
        query = query.filter(JobTicket.client_id == current_user.id)
    elif current_user.role == UserRole.TECHNICIAN:
        query = query.filter(JobTicket.technician_id == current_user.id)

    if status_filter:
        query = query.filter(JobTicket.status == status_filter)

    if pagination.search:
        term = f"%{pagination.search.strip()}%"
        query = query.filter(
            or_(
                JobTicket.ticket_code.ilike(term),
                JobTicket.device_name.ilike(term),
                JobTicket.serial_number.ilike(term),
            )
        )

    return (
        query.order_by(JobTicket.created_at.desc())
        .offset(pagination.skip)
        .limit(pagination.limit)
        .all()
    )

@router.get("/{job_id}", response_model=JobOut)
def get_job(
    job_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    job = (
        db.query(JobTicket)
        .options(joinedload(JobTicket.logs))
        .filter(JobTicket.id == job_id)
        .first()
    )
    if not job:
        raise HTTPException(status_code=404, detail="Job ticket not found")

    if current_user.role == UserRole.CLIENT and job.client_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to view this ticket")
    if current_user.role == UserRole.TECHNICIAN and job.technician_id != current_user.id:
        raise HTTPException(status_code=403, detail="Ticket not assigned to you")

    return job

@router.get("/{job_id}/receipt.pdf")
def download_job_receipt(
    job_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    job = db.query(JobTicket).filter(JobTicket.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job ticket not found")

    if current_user.role == UserRole.CLIENT and job.client_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to access this receipt")
    if current_user.role == UserRole.TECHNICIAN and job.technician_id != current_user.id:
        raise HTTPException(status_code=403, detail="Receipt restricted to assigned technician")

    pdf_buffer = generate_job_receipt_pdf(job)
    headers = {"Content-Disposition": f'attachment; filename="{job.ticket_code}-receipt.pdf"'}
    return StreamingResponse(pdf_buffer, media_type="application/pdf", headers=headers)

@router.patch("/{job_id}/assign", response_model=JobOut)
def assign_technician(
    job_id: int,
    payload: JobAssign,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    job = db.query(JobTicket).filter(JobTicket.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job ticket not found")
    if job.status in TERMINAL_STATUSES:
        raise HTTPException(status_code=400, detail="Cannot assign technician to a closed job")

    tech = (
        db.query(User)
        .filter(User.id == payload.technician_id, User.role == UserRole.TECHNICIAN)
        .first()
    )
    if not tech:
        raise HTTPException(status_code=404, detail="Technician not found")

    old_status = job.status
    job.technician_id = tech.id
    if job.status == JobStatus.RECEIVED:
        job.status = JobStatus.DIAGNOSING

    log = JobLog(
        job_id=job.id,
        changed_by_id=current_user.id,
        old_status=old_status,
        new_status=job.status,
        note=f"Assigned to {tech.full_name}. {payload.note or ''}".strip(),
    )
    db.add(log)
    db.commit()
    db.refresh(job)
    return job

@router.patch("/{job_id}/status", response_model=JobOut)
def update_job_status(
    job_id: int,
    payload: JobStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.TECHNICIAN)),
):
    job = db.query(JobTicket).filter(JobTicket.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job ticket not found")

    if job.status in TERMINAL_STATUSES:
        raise HTTPException(
            status_code=400, detail=f"Job is already closed ({job.status.value})"
        )

    if current_user.role == UserRole.TECHNICIAN:
        if job.technician_id != current_user.id:
            raise HTTPException(status_code=403, detail="You can only update your assigned jobs")
        if payload.status in TERMINAL_STATUSES:
            raise HTTPException(
                status_code=403, detail="Only an admin can mark a job delivered or cancelled"
            )

    old_status = job.status
    job.status = payload.status
    if payload.estimated_cost_ugx is not None:
        job.estimated_cost_ugx = payload.estimated_cost_ugx
    if payload.deposit_paid_ugx is not None:
        job.deposit_paid_ugx = payload.deposit_paid_ugx

    log = JobLog(
        job_id=job.id,
        changed_by_id=current_user.id,
        old_status=old_status,
        new_status=payload.status,
        note=payload.note,
    )
    db.add(log)
    db.commit()
    db.refresh(job)
    return job
