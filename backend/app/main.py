import asyncio, io, json, os, re, shutil, time
from collections import defaultdict, deque
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form, Query, Request, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session
from sqlalchemy import func

# EmailStr needs email-validator; use plain str validation instead to avoid dep
try:
    from .db import Base, engine, get_db, SessionLocal, ensure_runtime_columns, ensure_pgvector_extension
except Exception: raise
from .core import Settings, hash_password, verify_password, make_token, read_token, now, redact
from .models import User, Repository, AnalysisJob, RepoFile, FileProfile, Dependency, CodeChunk, ChatSession, ChatMessage
from .analysis.ingestion import validate_github_url, validate_branch, safe_extract_zip, clone_github, discover
from .analysis.graph import build_graph, metrics as graph_metrics, impact as graph_impact, direct_dependencies, direct_dependents, transitive, depth_of
from .analysis import ai as ai_mod
from .services.analysis_service import run_analysis

app=FastAPI(title="CodeAtlas API",version="1.0.0")
app.add_middleware(CORSMiddleware,allow_origins=Settings.CORS,allow_credentials=True,allow_methods=["*"],allow_headers=["*"])

# ---- simple in-memory rate limit (auth/chat/upload) ----
_rate=defaultdict(lambda: deque())
def rate_limit(req: Request, bucket="gen", limit=120, window=60):
    key=(req.client.host if req.client else "?",bucket); nowt=time.time(); q=_rate[key]
    while q and q[0]<nowt-window: q.popleft()
    if len(q)>=limit: raise HTTPException(429,"Rate limit exceeded")
    q.append(nowt)

@app.get("/health")
def health(): return {"status":"ok","version":"1.0.0"}

@app.get("/")
def root():
    return {"service": "CodeAtlas API", "version": "1.0.0", "status": "ok",
            "docs": "/docs", "api_base": "/api/v1", "frontend": "http://localhost:5173",
            "ai": ai_mod.provider_status()}

bearer=HTTPBearer(auto_error=False)
def get_user(creds: HTTPAuthorizationCredentials=Depends(bearer), db: Session=Depends(get_db)):
    if not creds: raise HTTPException(401,"Authentication required")
    data=read_token(creds.credentials)
    if not data: raise HTTPException(401,"Invalid or expired token")
    user=db.query(User).filter_by(id=data.get("sub"),email=data.get("email")).first()
    if not user: raise HTTPException(401,"User not found")
    return user

def get_repo(db, repo_id, user):
    r=db.query(Repository).filter_by(id=repo_id,user_id=user.id).first()
    if not r: raise HTTPException(404,"Repository not found")
    return r
def file_out(f):
    return {"id":f.id,"path":f.path,"language":f.language,"file_type":f.file_type,"size_bytes":f.size_bytes,"is_supported":f.is_supported,"analysis_status":f.analysis_status,"symbols":f.symbols or [],"external_imports":f.external_imports or [],"parse_error":f.parse_error}
def profile_out(p,f=None):
    if not p: return None
    return {"id":p.id,"file_id":p.file_id,"purpose":p.purpose,"contribution":p.contribution,"responsibilities":p.responsibilities or [],"architectural_role":p.architectural_role,"evidence":p.evidence or [],"profile_version":p.profile_version,"generation_method":p.generation_method,"created_at":p.created_at.isoformat() if p.created_at else None}

# ---- Auth ----
class AuthIn(BaseModel):
    email: str = Field(min_length=3,max_length=320); password: str = Field(min_length=8,max_length=200)
    model_config={"extra":"ignore"}
    def valid_email(self):
        if "@" not in self.email or "." not in self.email.split("@")[-1]: raise HTTPException(422,"Invalid email")

@app.post("/api/v1/auth/register",status_code=201)
def register(body: AuthIn, req: Request, db: Session=Depends(get_db)):
    rate_limit(req,"auth",20,60); body.valid_email()
    email=body.email.lower().strip()
    if db.query(User).filter_by(email=email).first(): raise HTTPException(409,"Email already registered")
    u=User(email=email,password_hash=hash_password(body.password)); db.add(u); db.commit(); db.refresh(u)
    return {"access_token":make_token(u.id,u.email),"token_type":"bearer","user":{"id":u.id,"email":u.email,"created_at":u.created_at.isoformat()}}
@app.post("/api/v1/auth/login")
def login(body: AuthIn, req: Request, db: Session=Depends(get_db)):
    rate_limit(req,"auth",20,60)
    u=db.query(User).filter_by(email=body.email.lower().strip()).first()
    if not u or not u.password_hash or not verify_password(body.password,u.password_hash): raise HTTPException(401,"Invalid credentials")
    return {"access_token":make_token(u.id,u.email),"token_type":"bearer","user":{"id":u.id,"email":u.email}}
@app.post("/api/v1/auth/logout")
def logout(user=Depends(get_user)): return {"status":"logged out (client should discard token)"}
@app.get("/api/v1/auth/me")
def me(user=Depends(get_user)): return {"id":user.id,"email":user.email,"created_at":user.created_at.isoformat() if user.created_at else None}

# Background work runs via asyncio.to_thread on a DETACHED task — never on the
# event loop and never via request-scoped BackgroundTasks. A slow/stuck
# analysis therefore cannot freeze the API.
_tasks=set()
def _spawn(fn, *args):
    t=asyncio.create_task(asyncio.to_thread(fn,*args))
    _tasks.add(t); t.add_done_callback(_tasks.discard)
    return t

def _create_job(db, repo_id, stage="queued"):
    job=AnalysisJob(repository_id=repo_id,status="queued",stage=stage,progress=0); db.add(job); db.commit(); db.refresh(job)
    repo=db.query(Repository).filter_by(id=repo_id).first(); repo.status="processing"; db.commit()
    return job

def _dispatch_analysis(db, repo_id, job):
    if Settings.CELERY_ENABLED:
        try:
            from .tasks import analyze_repository
            analyze_repository.delay(repo_id,job.id); return job
        except Exception: pass  # fallback to in-process thread
    _spawn(run_analysis,repo_id,job.id)
    return job

def sweep_orphaned_jobs(db):
    """At startup (in-process mode), queued/processing jobs belong to a dead
    worker — mark them failed instead of leaving the UI spinning forever."""
    if Settings.CELERY_ENABLED: return 0
    n=0
    for job in db.query(AnalysisJob).filter(AnalysisJob.status.in_(("queued","processing"))).all():
        job.status="failed"; job.stage="failed"
        job.error_details={"error":"orphaned by server restart"}
        job.completed_at=now(); n+=1
        repo=db.query(Repository).filter_by(id=job.repository_id).first()
        if repo and repo.status=="processing":
            repo.status="failed"; repo.error="Analysis interrupted by server restart — please re-analyse"
    if n: db.commit()
    return n

class GithubIn(BaseModel):
    repository_url: str; branch: str|None="main"; github_token: str|None=None; llm_enabled: bool|None=None
    model_config={"extra":"ignore"}
class RepoSettingsIn(BaseModel):
    llm_enabled: bool
    model_config={"extra":"ignore"}

@app.post("/api/v1/repositories/github",status_code=201)
async def import_github(body: GithubIn, req: Request, user=Depends(get_user), db: Session=Depends(get_db)):
    rate_limit(req,"import",20,60)
    try:
        owner,name=validate_github_url(body.repository_url); branch=validate_branch(body.branch or "main")
    except ValueError as e: raise HTTPException(422,str(e))
    repo=Repository(user_id=user.id,name=name,source_type="github",source_url=body.repository_url,branch=branch,status="processing",llm_enabled=True if body.llm_enabled is None else body.llm_enabled)
    db.add(repo); db.commit(); db.refresh(repo)
    storage=Settings.STORAGE_DIR/str(repo.id); repo.storage_path=str(storage); db.commit()
    # Clone in the BACKGROUND (never on the request path — a stalled clone must
    # not wedge the API). Job stage tracks: cloning -> analysis stages.
    job=AnalysisJob(repository_id=repo.id,status="queued",stage="cloning repository",progress=0)
    db.add(job); db.commit(); db.refresh(job)
    if Settings.CELERY_ENABLED:
        try:
            from .tasks import clone_and_analyze_repository
            clone_and_analyze_repository.delay(repo.id,job.id,body.repository_url,branch,body.github_token)
            return {"repository_id":repo.id,"job_id":job.id,"name":repo.name,"status":repo.status,"branch":branch,"commit_sha":None}
        except Exception: pass
    _spawn(_clone_and_analyze,repo.id,job.id,body.repository_url,branch,body.github_token)
    return {"repository_id":repo.id,"job_id":job.id,"name":repo.name,"status":repo.status,"branch":branch,"commit_sha":None}

def _clone_and_analyze(repo_id, job_id, url, branch, token):
    db=SessionLocal()
    try:
        repo=db.query(Repository).filter_by(id=repo_id).first()
        job=db.query(AnalysisJob).filter_by(id=job_id).first()
        if not repo or not job: return
        job.status="processing"; job.stage="cloning repository"; job.started_at=now(); db.commit()
        storage=Path(repo.storage_path)
        try:
            sha=clone_github(url,branch,storage,token)
        except Exception as e:
            repo.status="failed"; repo.error=str(e)[:500]
            job.status="failed"; job.stage="clone failed"; job.error_details={"error":str(e)[:500]}; job.completed_at=now()
            db.commit(); shutil.rmtree(storage,ignore_errors=True); return
        repo.commit_sha=sha; db.commit()
    finally:
        db.close()
    run_analysis(repo_id,job_id)

@app.post("/api/v1/repositories/upload",status_code=201)
async def upload_zip(req: Request, name: str=Form(None), llm_enabled: str=Form("true"), file: UploadFile=File(...), user=Depends(get_user), db: Session=Depends(get_db)):
    rate_limit(req,"import",20,60)
    if not file.filename or not file.filename.lower().endswith(".zip"): raise HTTPException(422,"Only .zip uploads are supported")
    data=await file.read()
    if len(data)>Settings.MAX_UPLOAD: raise HTTPException(413,"Upload exceeds size limit")
    repo=Repository(user_id=user.id,name=(name or Path(file.filename).stem or "uploaded-repository"),source_type="zip",status="pending",llm_enabled=str(llm_enabled).lower() not in ("false","0","off"))
    db.add(repo); db.commit(); db.refresh(repo)
    storage=Settings.STORAGE_DIR/str(repo.id); repo.storage_path=str(storage); db.commit()
    try:
        safe_extract_zip(data,storage,Settings.MAX_UPLOAD,Settings.MAX_EXPANDED,Settings.MAX_FILES)
        # unwrap single top-level folder if present
        entries=list(storage.iterdir())
        if len(entries)==1 and entries[0].is_dir():
            inner=entries[0]; tmp=storage.parent/(storage.name+"-unwrapped")
            shutil.move(str(inner),str(tmp)); shutil.rmtree(storage); shutil.move(str(tmp),str(storage))
    except ValueError as e:
        shutil.rmtree(storage,ignore_errors=True); repo.status="failed"; repo.error=str(e); db.commit()
        raise HTTPException(422,str(e))
    except Exception as e:
        shutil.rmtree(storage,ignore_errors=True); repo.status="failed"; repo.error=str(e); db.commit()
        raise HTTPException(422,f"Invalid archive: {e}")
    job=_dispatch_analysis(db,repo.id,_create_job(db,repo.id))
    return {"repository_id":repo.id,"job_id":job.id,"name":repo.name,"status":repo.status}

@app.get("/api/v1/repositories")
def list_repos(user=Depends(get_user), db: Session=Depends(get_db)):
    rows=db.query(Repository).filter_by(user_id=user.id).order_by(Repository.created_at.desc()).all()
    return [{"id":r.id,"name":r.name,"source_type":r.source_type,"source_url":r.source_url,"branch":r.branch,"commit_sha":r.commit_sha,"status":r.status,"error":r.error,"created_at":r.created_at.isoformat() if r.created_at else None,"llm_enabled":bool(getattr(r,"llm_enabled",True)),"llm_calls_total":getattr(r,"llm_calls_total",0) or 0,"llm_tokens_total":getattr(r,"llm_tokens_total",0) or 0,
             "file_count":db.query(RepoFile).filter_by(repository_id=r.id).count()} for r in rows]

@app.get("/api/v1/repositories/{repo_id}")
def get_repo_ep(repo_id: str, user=Depends(get_user), db: Session=Depends(get_db)):
    r=get_repo(db,repo_id,user)
    return {"id":r.id,"name":r.name,"source_type":r.source_type,"source_url":r.source_url,"branch":r.branch,"commit_sha":r.commit_sha,"status":r.status,"error":r.error,"created_at":r.created_at.isoformat() if r.created_at else None,"llm_enabled":bool(getattr(r,"llm_enabled",True)),"llm_calls_total":getattr(r,"llm_calls_total",0) or 0,"llm_tokens_total":getattr(r,"llm_tokens_total",0) or 0}

@app.patch("/api/v1/repositories/{repo_id}/settings")
def update_repo_settings(repo_id: str, body: RepoSettingsIn, user=Depends(get_user), db: Session=Depends(get_db)):
    r=get_repo(db,repo_id,user); r.llm_enabled=body.llm_enabled; db.commit()
    return {"id":r.id,"llm_enabled":bool(r.llm_enabled)}

@app.delete("/api/v1/repositories/{repo_id}")
def delete_repo(repo_id: str, user=Depends(get_user), db: Session=Depends(get_db)):
    r=get_repo(db,repo_id,user)
    if r.storage_path: shutil.rmtree(r.storage_path,ignore_errors=True)
    db.delete(r); db.commit(); return {"status":"deleted"}

@app.get("/api/v1/repositories/{repo_id}/analysis")
def analysis_status(repo_id: str, user=Depends(get_user), db: Session=Depends(get_db)):
    r=get_repo(db,repo_id,user)
    jobs=db.query(AnalysisJob).filter_by(repository_id=repo_id).order_by(AnalysisJob.created_at.desc()).all()
    return {"repository_id":repo_id,"status":r.status,"error":r.error,"jobs":[{"id":j.id,"status":j.status,"stage":j.stage,"progress":j.progress,"error_details":j.error_details,"started_at":j.started_at.isoformat() if j.started_at else None,"completed_at":j.completed_at.isoformat() if j.completed_at else None} for j in jobs]}

@app.post("/api/v1/repositories/{repo_id}/analyze",status_code=202)
async def reanalyze(repo_id: str, user=Depends(get_user), db: Session=Depends(get_db)):
    r=get_repo(db,repo_id,user)
    if not r.storage_path or not Path(r.storage_path).exists():
        # Ephemeral-storage hosts may have lost the clone: re-clone in background
        if r.source_type=="github" and r.source_url:
            job=_create_job(db,repo_id,stage="cloning repository")
            if Settings.CELERY_ENABLED:
                try:
                    from .tasks import clone_and_analyze_repository
                    clone_and_analyze_repository.delay(repo_id,job.id,r.source_url,r.branch or "main",None)
                    return {"job_id":job.id,"status":job.status}
                except Exception: pass
            _spawn(_clone_and_analyze,repo_id,job.id,r.source_url,r.branch or "main",None)
            return {"job_id":job.id,"status":job.status}
        raise HTTPException(409,"Repository files not available for re-analysis")
    job=_dispatch_analysis(db,repo_id,_create_job(db,repo_id)); return {"job_id":job.id,"status":job.status}

@app.post("/api/v1/jobs/{job_id}/stop")
def stop_job(job_id: str, user=Depends(get_user), db: Session=Depends(get_db)):
    """Cooperatively cancel a running analysis: flags the job; the worker
    checks between stages/files and aborts (see analysis_service._check_cancel)."""
    j=db.query(AnalysisJob).filter_by(id=job_id).first()
    if not j: raise HTTPException(404,"Job not found")
    get_repo(db,j.repository_id,user)  # ownership
    if j.status not in ("queued","processing"):
        raise HTTPException(409,f"Job is {j.status}; only queued/processing jobs can be stopped")
    j.status="cancelled"; j.stage="cancelling"; j.completed_at=now(); db.commit()
    return {"id":j.id,"repository_id":j.repository_id,"status":j.status}

@app.get("/api/v1/jobs/{job_id}")
def job_status(job_id: str, user=Depends(get_user), db: Session=Depends(get_db)):
    j=db.query(AnalysisJob).filter_by(id=job_id).first()
    if not j: raise HTTPException(404,"Job not found")
    get_repo(db,j.repository_id,user)  # ownership
    return {"id":j.id,"repository_id":j.repository_id,"status":j.status,"stage":j.stage,"progress":j.progress,"error_details":j.error_details}

def build_g(db, repo_id):
    files=db.query(RepoFile).filter_by(repository_id=repo_id).all()
    id2path={f.id:f.path for f in files}; path2file={f.path:f for f in files}
    deps=db.query(Dependency).filter_by(repository_id=repo_id).all()
    edges=[(id2path[d.source_file_id],id2path[d.target_file_id],d.relationship_type) for d in deps if d.target_file_id in id2path and d.resolution_status!="EXTERNAL"]
    g=build_graph([f.path for f in files],edges)
    return g,files,id2path,path2file,deps

@app.get("/api/v1/repositories/{repo_id}/statistics")
def statistics(repo_id: str, user=Depends(get_user), db: Session=Depends(get_db)):
    get_repo(db,repo_id,user); g,files,_,_,deps=build_g(db,repo_id)
    langs={}
    for f in files: langs[f.language]=langs.get(f.language,0)+1
    _repo=get_repo(db,repo_id,user)
    return {"total_files":len(files),"supported_files":sum(1 for f in files if f.is_supported),"language_distribution":langs,
            "dependency_count":sum(1 for d in deps if d.target_file_id),"unresolved_count":sum(1 for d in deps if d.resolution_status=="UNRESOLVED"),
            "external_count":sum(1 for d in deps if d.resolution_status=="EXTERNAL"),"graph":graph_metrics(g),
            "llm":{"enabled":bool(getattr(_repo,"llm_enabled",True)),"calls_total":getattr(_repo,"llm_calls_total",0) or 0,"tokens_total":getattr(_repo,"llm_tokens_total",0) or 0, **{k:v for k,v in ai_mod.provider_status().items() if k!="configured"}}}

@app.get("/api/v1/repositories/{repo_id}/files")
def list_files(repo_id: str, search: str="", language: str="", page: int=1, page_size: int=200, user=Depends(get_user), db: Session=Depends(get_db)):
    get_repo(db,repo_id,user)
    q=db.query(RepoFile).filter_by(repository_id=repo_id)
    if search: q=q.filter(RepoFile.path.contains(search))
    if language: q=q.filter(RepoFile.language==language)
    total=q.count(); rows=q.order_by(RepoFile.path).offset((page-1)*page_size).limit(page_size).all()
    return {"total":total,"page":page,"page_size":page_size,"files":[file_out(f) for f in rows]}

def get_file(db,repo_id,file_id,user):
    get_repo(db,repo_id,user)
    f=db.query(RepoFile).filter_by(id=file_id,repository_id=repo_id).first()
    if not f: raise HTTPException(404,"File not found")
    return f

@app.get("/api/v1/repositories/{repo_id}/files/{file_id}")
def file_detail(repo_id: str,file_id: str, user=Depends(get_user), db: Session=Depends(get_db)):
    f=get_file(db,repo_id,file_id,user)
    g,_,id2path,_,deps=build_g(db,repo_id)
    return {**file_out(f),"profile":profile_out(f.profile),"dependencies":direct_dependencies(g,f.path),"dependents":direct_dependents(g,f.path),
            "dependency_depth":depth_of(g,f.path)}

def _ensure_repo_files(repo):
    """Free-tier hosts have ephemeral filesystems: a spin-down wipes cloned
    sources while DB profiles persist. Lazily re-clone GitHub repos on demand."""
    dest=Path(repo.storage_path)
    if dest.exists() and any(dest.iterdir()): return True
    if repo.source_type!="github" or not repo.source_url: return False
    try:
        clone_github(repo.source_url, repo.branch or "main", dest)
        return dest.exists()
    except Exception:
        return False

@app.get("/api/v1/repositories/{repo_id}/files/{file_id}/source")
def file_source(repo_id: str,file_id: str, user=Depends(get_user), db: Session=Depends(get_db)):
    f=get_file(db,repo_id,file_id,user); repo=get_repo(db,repo_id,user)
    p=Path(repo.storage_path)/f.path
    if not p.exists():
        if _ensure_repo_files(repo) and p.exists(): pass
        else: raise HTTPException(404,"Source unavailable")
    return {"file_id":f.id,"path":f.path,"language":f.language,"content":redact(p.read_text(errors="ignore")),"lines":p.read_text(errors="ignore").count("\n")+1}

@app.get("/api/v1/repositories/{repo_id}/files/{file_id}/dependencies")
def file_deps(repo_id: str,file_id: str, user=Depends(get_user), db: Session=Depends(get_db)):
    f=get_file(db,repo_id,file_id,user); g,_,_,_,_=build_g(db,repo_id)
    return {"file":f.path,"direct":direct_dependencies(g,f.path),"transitive":transitive(g,f.path,reverse=False)}

@app.get("/api/v1/repositories/{repo_id}/files/{file_id}/dependents")
def file_dependents(repo_id: str,file_id: str, user=Depends(get_user), db: Session=Depends(get_db)):
    f=get_file(db,repo_id,file_id,user); g,_,_,_,_=build_g(db,repo_id)
    return {"file":f.path,"direct":direct_dependents(g,f.path),"transitive":transitive(g,f.path,reverse=True)}

@app.post("/api/v1/repositories/{repo_id}/files/{file_id}/impact")
def impact_ep(repo_id: str,file_id: str, user=Depends(get_user), db: Session=Depends(get_db)):
    f=get_file(db,repo_id,file_id,user); g,_,_,_,_=build_g(db,repo_id)
    return graph_impact(g,f.path)

@app.get("/api/v1/repositories/{repo_id}/graph")
def graph_ep(repo_id: str, language: str="", relationship_type: str="", search: str="", page: int=1, page_size: int=500, user=Depends(get_user), db: Session=Depends(get_db)):
    get_repo(db,repo_id,user); g,files,id2path,path2file,deps=build_g(db,repo_id)
    nodes=[]; keep=set()
    for f in files:
        if language and f.language!=language: continue
        if search and search.lower() not in f.path.lower(): continue
        keep.add(f.path); nodes.append({"id":f.path,"path":f.path,"language":f.language,"file_type":f.file_type,"in_degree":g.in_degree(f.path) if f.path in g else 0,"out_degree":g.out_degree(f.path) if f.path in g else 0})
    edges=[]
    for d in deps:
        if not d.target_file_id or d.target_file_id not in id2path: continue
        if relationship_type and d.relationship_type!=relationship_type: continue
        s=id2path.get(d.source_file_id); t=id2path[d.target_file_id]
        if s in keep and t in keep: edges.append({"source":s,"target":t,"relationship_type":d.relationship_type,"resolution_status":d.resolution_status,"source_line":d.source_line})
    start=(page-1)*page_size
    return {"nodes":nodes[start:start+page_size],"edges":edges,"total_nodes":len(nodes),"total_edges":len(edges),"page":page,"page_size":page_size}

@app.get("/api/v1/repositories/{repo_id}/graph/neighborhood/{file_id}")
def neighborhood(repo_id: str,file_id: str, depth: int=1, user=Depends(get_user), db: Session=Depends(get_db)):
    f=get_file(db,repo_id,file_id,user); g,_,_,path2file,_=build_g(db,repo_id)
    nodes={f.path}; edges=[]
    # BFS both directions
    frontier={f.path}
    for _ in range(max(1,min(depth,5))):
        nxt=set()
        for n in frontier:
            for nb in list(g.successors(n))+list(g.predecessors(n)) if n in g else []:
                nodes.add(nb); nxt.add(nb); edges.append({"source":n,"target":nb,"relationship_type":g[n][nb]["relationship_type"] if g.has_edge(n,nb) else "IMPORTS"})
        frontier=nxt
    return {"center":f.path,"nodes":[{"id":p,"path":p,"language":path2file[p].language if p in path2file else "other"} for p in sorted(nodes)],"edges":edges}

@app.get("/api/v1/repositories/{repo_id}/graph/metrics")
def metrics_ep(repo_id: str, user=Depends(get_user), db: Session=Depends(get_db)):
    get_repo(db,repo_id,user); g,_,_,_,_=build_g(db,repo_id); return graph_metrics(g)

class ChatIn(BaseModel):
    message: str=Field(min_length=1,max_length=4000); session_id: str|None=None
    model_config={"extra":"ignore"}

@app.post("/api/v1/repositories/{repo_id}/chat")
def chat(repo_id: str, body: ChatIn, req: Request, user=Depends(get_user), db: Session=Depends(get_db)):
    rate_limit(req,"chat",30,60)
    repo=get_repo(db,repo_id,user)
    if body.session_id:
        sess=db.query(ChatSession).filter_by(id=body.session_id,repository_id=repo_id,user_id=user.id).first()
        if not sess: raise HTTPException(404,"Chat session not found")
    else:
        sess=ChatSession(repository_id=repo_id,user_id=user.id); db.add(sess); db.commit(); db.refresh(sess)
    prior=[{"role":m.role,"content":m.content} for m in sorted(sess.messages,key=lambda x:x.created_at)][-6:]
    db.add(ChatMessage(session_id=sess.id,role="user",content=body.message)); db.commit()
    # hybrid retrieval: embedding cosine + identifier/keyword overlap boost
    qemb=ai_mod.embed_query(body.message, local_only=not getattr(repo,"llm_enabled",True))
    qtoks=set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", body.message.lower()))
    _chunks_q=db.query(CodeChunk).join(RepoFile).filter(RepoFile.repository_id==repo_id)
    try:
        if db.bind is not None and db.bind.dialect.name=="postgresql" and len(qemb)==768:
            _chunks_q=_chunks_q.order_by(CodeChunk.embedding.cosine_distance(qemb)).limit(100)  # pgvector index path
    except Exception: pass
    chunks=_chunks_q.all()
    scored=[]
    for c in chunks:
        s=ai_mod.cosine(qemb,c.embedding or [])
        toks=set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", c.content.lower()))
        overlap=len(qtoks & toks)/len(qtoks) if qtoks else 0
        final=s+0.3*overlap
        if final>0: scored.append((final,c))
    scored.sort(key=lambda x:-x[0]); top=scored[:6]
    # graph-aware: if question asks dependents/dependencies, resolve by named file
    files=db.query(RepoFile).filter_by(repository_id=repo_id).all(); path2f={f.path:f for f in files}
    g,_,_,_,_=build_g(db,repo_id)
    extra=""; citations=[]
    low=body.message.lower()
    named=[f for f in files if f.path.lower() in low or f.path.split("/")[-1].lower() in low]
    for f in named:
        if "depend" in low and ("who" in low or "which" in low) and "on" not in low.split("depend")[-1][:3]:
            deps=direct_dependents(g,f.path); extra+=f"\nFiles that depend on {f.path}: {', '.join(deps) or 'none'}.\n"; citations.append({"file_id":f.id,"path":f.path,"line_start":None,"line_end":None})
        elif "depend" in low:
            deps=direct_dependencies(g,f.path); extra+=f"\n{f.path} depends on: {', '.join(deps) or 'none'}.\n"; citations.append({"file_id":f.id,"path":f.path,"line_start":None,"line_end":None})
    for s,c in top:
        f=db.query(RepoFile).filter_by(id=c.file_id).first()
        if f: citations.append({"file_id":f.id,"path":f.path,"line_start":c.start_line,"line_end":c.end_line,"score":round(s,4)})
    citations=sorted({json.dumps(c,sort_keys=True):c for c in citations}.values(), key=lambda c:(c["path"],c.get("line_start") or 0))
    context="\n".join([f"[{c.file.path} lines {c.start_line}-{c.end_line}]\n{redact(c.content[:1500])}" for _,c in top])
    allowed={c["path"] for c in citations} | {f.path for f in named}
    _usage_start=ai_mod.usage_snapshot()
    llm=ai_mod.maybe_llm_answer(body.message, context+extra, history=prior, allowed_paths=allowed, llm_enabled=bool(getattr(repo,"llm_enabled",True)))
    _d=ai_mod.usage_delta(_usage_start)
    if _d["calls"]:
        repo.llm_calls_total=(getattr(repo,"llm_calls_total",0) or 0)+_d["calls"]; repo.llm_tokens_total=(getattr(repo,"llm_tokens_total",0) or 0)+_d["tokens"]; db.commit()
    if llm:
        answer=llm
    elif not top and not extra:
        answer="I could not find sufficient evidence in this repository to answer confidently. Try asking about a specific file, symbol, or feature present in the codebase."
    else:
        parts=[]
        if extra: parts.append(extra.strip())
        if top:
            parts.append("Based on the most relevant retrieved code:")
            for s,c in top[:4]:
                f=db.query(RepoFile).filter_by(id=c.file_id).first()
                snippet=" ".join(redact(c.content).split())[:280]
                parts.append(f"- {f.path} (lines {c.start_line}-{c.end_line}): {snippet}")
        answer="\n".join(parts)
    msg=ChatMessage(session_id=sess.id,role="assistant",content=answer,citations=citations); db.add(msg); db.commit(); db.refresh(msg)
    return {"session_id":sess.id,"message_id":msg.id,"content":answer,"citations":citations}

@app.get("/api/v1/repositories/{repo_id}/chat/sessions")
def list_sessions(repo_id: str, user=Depends(get_user), db: Session=Depends(get_db)):
    get_repo(db,repo_id,user)
    rows=db.query(ChatSession).filter_by(repository_id=repo_id,user_id=user.id).order_by(ChatSession.created_at.desc()).all()
    return [{"id":s.id,"created_at":s.created_at.isoformat() if s.created_at else None,"message_count":len(s.messages)} for s in rows]

@app.get("/api/v1/chat/sessions/{session_id}")
def get_session(session_id: str, user=Depends(get_user), db: Session=Depends(get_db)):
    s=db.query(ChatSession).filter_by(id=session_id,user_id=user.id).first()
    if not s: raise HTTPException(404,"Session not found")
    return {"id":s.id,"repository_id":s.repository_id,"messages":[{"id":m.id,"role":m.role,"content":m.content,"citations":m.citations or [],"created_at":m.created_at.isoformat() if m.created_at else None} for m in sorted(s.messages,key=lambda x:x.created_at)]}

@app.get("/api/v1/ai/status")
def ai_status(user=Depends(get_user)):
    return ai_mod.provider_status()

@app.get("/api/v1/repositories/{repo_id}/report")
def report(repo_id: str, user=Depends(get_user), db: Session=Depends(get_db)):
    repo=get_repo(db,repo_id,user); g,files,_,_,deps=build_g(db,repo_id); m=graph_metrics(g)
    roles={}
    for f in files:
        if f.profile and f.profile.architectural_role: roles[f.profile.architectural_role]=roles.get(f.profile.architectural_role,0)+1
    dirs={}
    for f in files:
        top=f.path.split("/")[0] if "/" in f.path else "(root)"; dirs[top]=dirs.get(top,0)+1
    hotspots=[x for x in m["most_depended_upon"][:5]]
    return {"repository":repo.name,"status":repo.status,"overview":f"{repo.name}: {len(files)} files, {m['edge_count']} internal dependencies, {m['component_count']} connected component(s).",
            "language_distribution":{l:sum(1 for f in files if f.language==l) for l in sorted({f.language for f in files})},
            "directory_structure":dirs,"architectural_roles":roles,"dependency_statistics":{"edges":m["edge_count"],"nodes":m["node_count"],"has_cycles":m["has_cycles"]},
            "most_depended_upon":m["most_depended_upon"],"highest_fan_out":m["highest_fan_out"],"disconnected_components":[c for c in m["components"] if c["size"]==1][:20],
            "components":m["components"],"potential_hotspots":hotspots,
            "overview_source":"deterministic","hotspot_notes":[],
            "llm":{"enabled":bool(getattr(repo,"llm_enabled",True)),"calls_total":getattr(repo,"llm_calls_total",0) or 0,"tokens_total":getattr(repo,"llm_tokens_total",0) or 0},
            "important_files":[{"path":x["path"],"reason":x} for x in m["most_depended_upon"][:10]]}

@app.post("/api/v1/repositories/{repo_id}/report/generate")
def report_generate(repo_id: str, user=Depends(get_user), db: Session=Depends(get_db)):
    """Deterministic stats + LLM-written overview (validated against the stats)."""
    data=report(repo_id,user,db)
    _r=get_repo(db,repo_id,user)
    _start=ai_mod.usage_snapshot()
    overview,notes,method=ai_mod.maybe_llm_report_overview(data, llm_enabled=bool(getattr(_r,"llm_enabled",True)))
    _d=ai_mod.usage_delta(_start)
    if _d["calls"]:
        _r.llm_calls_total=(getattr(_r,"llm_calls_total",0) or 0)+_d["calls"]; _r.llm_tokens_total=(getattr(_r,"llm_tokens_total",0) or 0)+_d["tokens"]; db.commit()
        data["llm"]={"enabled":bool(getattr(_r,"llm_enabled",True)),"calls_total":_r.llm_calls_total,"tokens_total":_r.llm_tokens_total}
    if overview:
        data["overview"]=overview; data["hotspot_notes"]=notes; data["overview_source"]=method
    return data

@app.on_event("startup")
def startup():
    ensure_runtime_columns()
    ensure_pgvector_extension()
    Base.metadata.create_all(bind=engine)  # dev convenience; production uses Alembic (see docs/database.md)
    _db=SessionLocal()
    try: sweep_orphaned_jobs(_db)
    finally: _db.close()
    # If DATABASE_URL is postgres in production, alembic upgrade is the intended path; create_all is idempotent-safe fallback for MVP boot.
    Path(Settings.STORAGE_DIR).mkdir(parents=True,exist_ok=True)
