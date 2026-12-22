from datetime import UTC, datetime
from uuid import UUID, uuid7

from fastapi import APIRouter, FastAPI, HTTPException, Response, status

from models import Job, JobCreate, JobStatus

app = FastAPI(title="Jobs API", version="0.1.0")
jobs = APIRouter(prefix="/jobs", tags=["jobs"])

# In-memory store: lost on restart, separate per replica. Replaced in stage 3.
store: dict[UUID, Job] = {}


@app.get("/livez", include_in_schema=False)
async def livez() -> None:
    return


@app.get("/readyz", include_in_schema=False)
async def readyz() -> None:
    return


@jobs.post("", status_code=status.HTTP_202_ACCEPTED)
def create_job(body: JobCreate, response: Response) -> Job:
    job = Job(
        **body.model_dump(),
        id=uuid7(),
        status=JobStatus.QUEUED,
        created_at=datetime.now(UTC),
    )
    store[job.id] = job
    response.headers["Location"] = f"/jobs/{job.id}"
    return job


@jobs.get("/{job_id}")
def get_job(job_id: UUID) -> Job:
    job = store.get(job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Job not found"
        )
    return job


@jobs.get("")
def get_jobs() -> list[Job]:
    return list(store.values())


app.include_router(jobs)
