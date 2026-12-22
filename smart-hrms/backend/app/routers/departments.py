from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.audit import log_audit
from app.core.database import get_db
from app.core.dependencies import (
    CurrentUserContext,
    ROLE_ADMIN,
    ROLE_HR,
    get_current_user,
    require_roles,
)
from app.core.rate_limit import get_client_ip
from app.models.organization import Department, Designation, Employee
from app.schemas.company import (
    DepartmentCreate,
    DepartmentUpdate,
    DesignationCreate,
    DesignationUpdate,
)

router = APIRouter(prefix="/api", tags=["Departments & Designations"])


@router.get("/departments")
def list_departments(
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    depts = (
        db.query(Department)
        .filter(Department.company_id == ctx.company_id)
        .order_by(Department.name.asc())
        .all()
    )
    emp_counts = {}
    for emp_dept_id, in (
        db.query(Employee.department_id)
        .filter(Employee.company_id == ctx.company_id, Employee.employment_status != "inactive")
        .all()
    ):
        if emp_dept_id:
            emp_counts[emp_dept_id] = emp_counts.get(emp_dept_id, 0) + 1

    return [
        {
            "id": d.id,
            "name": d.name,
            "code": d.code,
            "description": d.description,
            "is_active": d.is_active,
            "employee_count": emp_counts.get(d.id, 0),
            "created_at": d.created_at.isoformat() if d.created_at else None,
        }
        for d in depts
    ]


@router.post("/departments", status_code=status.HTTP_201_CREATED)
def create_department(
    payload: DepartmentCreate,
    request: Request,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    exists = (
        db.query(Department)
        .filter(
            Department.company_id == ctx.company_id,
            Department.name == payload.name.strip(),
        )
        .first()
    )
    if exists:
        raise HTTPException(status_code=409, detail="Department with this name already exists.")

    dept = Department(
        company_id=ctx.company_id,
        name=payload.name.strip(),
        code=payload.code.strip().upper() if payload.code else None,
        description=payload.description,
    )
    db.add(dept)
    db.flush()
    log_audit(
        db,
        action="department.created",
        entity_type="department",
        company_id=ctx.company_id,
        user_id=ctx.user.id,
        entity_id=dept.id,
        ip_address=get_client_ip(request),
        details={"name": dept.name},
    )
    db.commit()
    db.refresh(dept)
    return {"id": dept.id, "name": dept.name, "code": dept.code, "description": dept.description, "is_active": dept.is_active}


@router.put("/departments/{dept_id}")
def update_department(
    dept_id: int,
    payload: DepartmentUpdate,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    dept = (
        db.query(Department)
        .filter(Department.id == dept_id, Department.company_id == ctx.company_id)
        .first()
    )
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(dept, k, v.strip() if isinstance(v, str) and k == "name" else v)
    db.commit()
    db.refresh(dept)
    return {"id": dept.id, "name": dept.name, "code": dept.code, "description": dept.description, "is_active": dept.is_active}


@router.delete("/departments/{dept_id}")
def delete_department(
    dept_id: int,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    dept = (
        db.query(Department)
        .filter(Department.id == dept_id, Department.company_id == ctx.company_id)
        .first()
    )
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found.")
    dept.is_active = False
    db.commit()
    return {"message": "Department deactivated."}


@router.get("/designations")
def list_designations(
    department_id: int | None = None,
    ctx: CurrentUserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Designation).filter(Designation.company_id == ctx.company_id)
    if department_id is not None:
        q = q.filter(Designation.department_id == department_id)
    items = q.order_by(Designation.title.asc()).all()
    return [
        {
            "id": d.id,
            "department_id": d.department_id,
            "title": d.title,
            "level": d.level,
            "description": d.description,
            "is_active": d.is_active,
        }
        for d in items
    ]


@router.post("/designations", status_code=status.HTTP_201_CREATED)
def create_designation(
    payload: DesignationCreate,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    if payload.department_id:
        dept = (
            db.query(Department)
            .filter(Department.id == payload.department_id, Department.company_id == ctx.company_id)
            .first()
        )
        if not dept:
            raise HTTPException(status_code=404, detail="Department not found in your company.")

    exists = (
        db.query(Designation)
        .filter(
            Designation.company_id == ctx.company_id,
            Designation.title == payload.title.strip(),
        )
        .first()
    )
    if exists:
        raise HTTPException(status_code=409, detail="Designation with this title already exists.")

    desig = Designation(
        company_id=ctx.company_id,
        department_id=payload.department_id,
        title=payload.title.strip(),
        level=payload.level,
        description=payload.description,
    )
    db.add(desig)
    db.commit()
    db.refresh(desig)
    return {
        "id": desig.id,
        "department_id": desig.department_id,
        "title": desig.title,
        "level": desig.level,
        "description": desig.description,
        "is_active": desig.is_active,
    }


@router.put("/designations/{desig_id}")
def update_designation(
    desig_id: int,
    payload: DesignationUpdate,
    ctx: CurrentUserContext = Depends(require_roles(ROLE_ADMIN, ROLE_HR)),
    db: Session = Depends(get_db),
):
    desig = (
        db.query(Designation)
        .filter(Designation.id == desig_id, Designation.company_id == ctx.company_id)
        .first()
    )
    if not desig:
        raise HTTPException(status_code=404, detail="Designation not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(desig, k, v)
    db.commit()
    db.refresh(desig)
    return {"id": desig.id, "title": desig.title, "department_id": desig.department_id, "level": desig.level, "is_active": desig.is_active}
