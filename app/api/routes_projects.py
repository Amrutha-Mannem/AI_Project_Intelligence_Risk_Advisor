import json
from pathlib import Path
from typing import List, Dict
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
import uuid

router = APIRouter(prefix="/api/projects", tags=["Project Management"])

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
PROJECTS_FILE = DATA_DIR / "projects.json"

def _load_projects() -> Dict[str, Dict]:
    if PROJECTS_FILE.exists():
        return json.loads(PROJECTS_FILE.read_text())
    return {}

def _save_projects(projects: Dict[str, Dict]):
    PROJECTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROJECTS_FILE.write_text(json.dumps(projects, indent=2))

class ProjectCreate(BaseModel):
    name: str
    description: str | None = None

class ProjectOut(BaseModel):
    id: str = Field(..., alias="project_id")
    name: str
    description: str | None = None
    document_ids: List[str] = Field(default_factory=list)

@router.post("/", response_model=ProjectOut)
def create_project(payload: ProjectCreate):
    projects = _load_projects()
    project_id = uuid.uuid4().hex
    projects[project_id] = {
        "project_id": project_id,
        "name": payload.name,
        "description": payload.description,
        "document_ids": []
    }
    _save_projects(projects)
    return projects[project_id]

@router.get("/", response_model=List[ProjectOut])
def list_projects():
    projects = _load_projects()
    return list(projects.values())

@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: str):
    projects = _load_projects()
    if project_id not in projects:
        raise HTTPException(status_code=404, detail="Project not found")
    return projects[project_id]

@router.post("/{project_id}/add-documents", response_model=ProjectOut)
def add_documents_to_project(project_id: str, document_ids: List[str]):
    """Associate already uploaded document IDs with a project.
    The document IDs correspond to the `document_id` returned by the upload endpoint.
    """
    projects = _load_projects()
    if project_id not in projects:
        raise HTTPException(status_code=404, detail="Project not found")
    proj = projects[project_id]
    for doc_id in document_ids:
        if doc_id not in proj["document_ids"]:
            proj["document_ids"].append(doc_id)
    _save_projects(projects)
    return proj

@router.delete("/{project_id}")
def delete_project(project_id: str):
    projects = _load_projects()
    if project_id not in projects:
        raise HTTPException(status_code=404, detail="Project not found")
    del projects[project_id]
    _save_projects(projects)
    return {"status": "success", "message": f"Project {project_id} deleted"}
