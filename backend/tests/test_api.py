import io, os, sys, zipfile
os.environ["DATABASE_URL"]="sqlite:///./test_codeatlas.db"
os.environ["STORAGE_DIR"]="./test_data/repos"
os.environ["AI_PROVIDER"]="none"
sys.path.insert(0, os.path.join(os.path.dirname(__file__),".."))
import pytest
from fastapi.testclient import TestClient

@pytest.fixture(scope="module")
def client():
    # fresh db file
    try: os.remove("./test_codeatlas.db")
    except Exception: pass
    from app.main import app
    with TestClient(app) as c: yield c

def auth(c):
    r=c.post("/api/v1/auth/register",json={"email":"a@test.dev","password":"password123"})
    assert r.status_code==201, r.text
    return {"Authorization":"Bearer "+r.json()["access_token"]}

def make_zip():
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w") as z:
        z.writestr("pkg/__init__.py","")
        z.writestr("pkg/models.py","class Product:\n    pass\ndef create_product():\n    return Product()\n")
        z.writestr("pkg/controllers.py","from pkg.models import Product\ndef handle():\n    return Product()\n")
        z.writestr("app.py","from pkg.controllers import handle\nimport os\ndef main(): pass\n")
        z.writestr("web/index.ts","import {x} from '../pkg/models';\nexport const y=1;\n")
        z.writestr("README.md","# Demo\n")
    return buf.getvalue()

def test_full_flow(client):
    h=auth(client)
    r=client.post("/api/v1/repositories/upload",headers=h,files={"file":("repo.zip",make_zip(),"application/zip")},data={"name":"demo"})
    assert r.status_code==201, r.text
    repo=r.json()["repository_id"]; job=r.json()["job_id"]
    # TestClient runs bg tasks after response; poll briefly
    for _ in range(20):
        j=client.get(f"/api/v1/jobs/{job}",headers=h)
        if j.json()["status"] in ("completed","failed"): break
    assert j.json()["status"]=="completed", j.text
    stats=client.get(f"/api/v1/repositories/{repo}/statistics",headers=h).json()
    assert stats["total_files"]>=5 and stats["dependency_count"]>=2, stats
    files=client.get(f"/api/v1/repositories/{repo}/files",headers=h).json()["files"]
    model=[f for f in files if f["path"]=="pkg/models.py"][0]
    det=client.get(f"/api/v1/repositories/{repo}/files/{model['id']}",headers=h).json()
    assert det["profile"] and det["profile"]["architectural_role"] and det["profile"]["evidence"]
    assert "pkg/controllers.py" in det["dependents"]
    imp=client.post(f"/api/v1/repositories/{repo}/files/{model['id']}/impact",headers=h).json()
    assert "pkg/controllers.py" in imp["direct_dependents"] and imp["affected_count"]>=1
    g=client.get(f"/api/v1/repositories/{repo}/graph",headers=h).json()
    assert g["total_edges"]>=2
    chat=client.post(f"/api/v1/repositories/{repo}/chat",headers=h,json={"message":"What does pkg/models.py define? Which files depend on pkg/models.py?"})
    assert chat.status_code==200, chat.text
    assert chat.json()["citations"] and all(os.path.basename(c["path"]) for c in chat.json()["citations"])
    # ownership
    h2={"Authorization":"Bearer "+client.post("/api/v1/auth/register",json={"email":"b@test.dev","password":"password123"}).json()["access_token"]}
    assert client.get(f"/api/v1/repositories/{repo}",headers=h2).status_code==404
    rep=client.get(f"/api/v1/repositories/{repo}/report",headers=h)
    assert rep.status_code==200 and "most_depended_upon" in rep.json()
    ai_st=client.get("/api/v1/ai/status",headers=h)
    assert ai_st.status_code==200 and ai_st.json()["configured"] is False  # AI_PROVIDER=none in tests
    # AI consent toggle + usage fields in statistics
    assert stats["llm"]["enabled"] is True and stats["llm"]["calls_total"]==0
    st=client.patch(f"/api/v1/repositories/{repo}/settings",headers=h,json={"llm_enabled":False})
    assert st.status_code==200 and st.json()["llm_enabled"] is False
    assert client.get(f"/api/v1/repositories/{repo}",headers=h).json()["llm_enabled"] is False
    assert client.patch(f"/api/v1/repositories/{repo}/settings",headers=h,json={"llm_enabled":True}).status_code==200
    # report generate falls back deterministically when no provider configured
    rg=client.post(f"/api/v1/repositories/{repo}/report/generate",headers=h)
    assert rg.status_code==200 and rg.json()["overview_source"]=="deterministic"
    # stop on a completed job conflicts; unknown job 404s
    assert client.post(f"/api/v1/jobs/{job}/stop",headers=h).status_code==409
    assert client.post("/api/v1/jobs/nonexistent-id/stop",headers=h).status_code==404
    # orphan sweep: a job left processing by a dead worker is marked failed at startup
    from app.db import SessionLocal as _SL
    from app.models import AnalysisJob as _AJ
    from app.main import sweep_orphaned_jobs
    _s=_SL(); _j=_s.query(_AJ).filter_by(id=job).first(); _j.status="processing"; _s.commit()
    assert sweep_orphaned_jobs(_s)>=1
    _s.refresh(_j); assert _j.status=="failed"; _s.close()
    assert client.delete(f"/api/v1/repositories/{repo}",headers=h).status_code==200

def test_root_endpoint(client):
    r=client.get("/")
    assert r.status_code==200
    j=r.json()
    assert j["service"]=="CodeAtlas API" and j["docs"]=="/docs" and j["api_base"]=="/api/v1" and "configured" in j["ai"]

def test_traversal_upload_rejected(client):
    h={"Authorization":"Bearer "+client.post("/api/v1/auth/login",json={"email":"a@test.dev","password":"password123"}).json()["access_token"]}
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w") as z: z.writestr("../../evil.py","x=1")
    r=client.post("/api/v1/repositories/upload",headers=h,files={"file":("evil.zip",buf.getvalue(),"application/zip")})
    assert r.status_code==422

def test_bad_github_url(client):
    h={"Authorization":"Bearer "+client.post("/api/v1/auth/login",json={"email":"a@test.dev","password":"password123"}).json()["access_token"]}
    r=client.post("/api/v1/repositories/github",headers=h,json={"repository_url":"https://example.com/x/y","branch":"main"})
    assert r.status_code==422
