import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload
from app.auth import get_current_user, require_roles
from app.database import get_db
from app.models import JobLog, JobStatus, JobTicket, User, UserRole
from app.schemas import JobAssign, JobCreate, JobOut, JobStatusUpdate

router = APIRouter(prefix="/jobs", tags=["Repair Jobs"])

TERMINAL_STATUSES = {JobStatus.DELIVERED, JobStatus.CANCELLED}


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
    db.flush()  # Obtain job.id before creating initial log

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

    return query.order_by(JobTicket.created_at.desc()).all()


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

