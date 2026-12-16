import ast, json, re
from pathlib import Path
from ..db import SessionLocal
from ..models import Repository, AnalysisJob, RepoFile, FileProfile, Dependency, CodeChunk
from ..core import Settings, now, redact
from ..analysis.ingestion import discover, hash_file
from ..analysis.parsers import parse_file
from ..analysis.resolver import Resolver
from ..analysis.graph import build_graph
from ..analysis import ai as ai_mod

def _read(p):
    try: return Path(p).read_text(encoding="utf-8",errors="ignore")
    except Exception: return ""

def _docstring(text):
    try:
        t=ast.parse(text)
        for n in t.body:
            if isinstance(n,(ast.Module,)):
                d=ast.get_docstring(n); 
                if d: return d
        d=ast.get_docstring(t); return d or ""
    except Exception: return ""

def _alias_map(root: Path):
    # minimal tsconfig paths support: {"@/*": ["./src/*"]} etc.
    cfg=root/"tsconfig.json"
    if cfg.exists():
        try:
            raw=re.sub(r"//.*","",cfg.read_text(errors="ignore"))
            data=json.loads(raw); paths=data.get("compilerOptions",{}).get("paths",{})
            out={}
            for k,v in paths.items():
                if v: out[k]=v[0].replace("./","")
            if out: return out
        except Exception: pass
    return {"@/*":"/*"}

def run_analysis(repo_id, job_id):
    db=SessionLocal()
    try:
        repo=db.query(Repository).filter_by(id=repo_id).first()
        job=db.query(AnalysisJob).filter_by(id=job_id).first()
        if not repo or not job: return
        job.status="processing"; job.started_at=now(); job.stage="discovering files"; db.commit()
        root=Path(repo.storage_path)
        if not root.exists(): raise RuntimeError("Repository storage missing")
        items=discover(root)
        # LLM profile cache: reuse prior profiles when content+model unchanged (never pay twice)
        profile_cache={}
        for old in db.query(RepoFile).filter_by(repository_id=repo_id).all():
            if old.profile and old.profile.generation_method and old.profile.generation_method.startswith("llm:"):
                profile_cache[old.path]=(old.content_hash, old.profile)
        # idempotency on retry: clear prior derived data
        db.query(Dependency).filter_by(repository_id=repo_id).delete(synchronize_session=False)
        old_files=db.query(RepoFile).filter_by(repository_id=repo_id).all()
        for f in old_files: db.delete(f)
        db.commit()
        job.stage="indexing files"; job.progress=10; db.commit()
        file_objs={}; paths=[]
        for it in items:
            paths.append(it["path"])
            too_big = it["size_bytes"]>2_000_000
            f=RepoFile(repository_id=repo_id,path=it["path"],language=it["language"],file_type=it["file_type"],
                       size_bytes=it["size_bytes"],content_hash=hash_file(it["abs"]),is_supported=it["is_supported"],
                       analysis_status="pending" if it["is_supported"] and not too_big else ("unsupported" if not it["is_supported"] else "skipped-large"))
            db.add(f); file_objs[it["path"]]=(f,it)
        db.commit()
        for f,_ in file_objs.values(): db.refresh(f)
        path_by_id={v[0].id:v[1]["path"] for v in file_objs.values()}
        id_by_path={v[1]["path"]:v[0].id for v in file_objs.values()}
        resolver=Resolver(paths); alias=_alias_map(root)
        job.stage="parsing"; job.progress=30; db.commit()
        parsed={}  # path -> ParseResult
        deps_to_add=[]
        for path,(f,it) in file_objs.items():
            if not f.is_supported or f.analysis_status=="skipped-large": continue
            text=_read(it["abs"])
            res=parse_file(f.language,text); parsed[path]=res
            f.symbols=[s.__dict__ for s in res.symbols]
            f.external_imports=[]
            if res.error:
                f.analysis_status="failed"; f.parse_error=res.error; continue
            f.analysis_status="parsed"
            for imp in res.imports:
                r=resolver.resolve(path,f.language,imp,alias)
                if r.status=="EXTERNAL": f.external_imports.append(imp.specifier)
                deps_to_add.append((f,imp,r,text))
        db.commit()
        job.stage="resolving dependencies"; job.progress=55; db.commit()
        # dedupe edges (source,target,rel)
        seen=set()
        for f,imp,r,text in deps_to_add:
            if r.target_path and id_by_path.get(r.target_path):
                key=(f.id,id_by_path[r.target_path],imp.relationship_type)
                if key in seen: continue
                seen.add(key)
            db.add(Dependency(repository_id=repo_id,source_file_id=f.id,target_file_id=id_by_path.get(r.target_path) if r.target_path else None,
                              target_path=r.target_path,raw_specifier=imp.specifier,relationship_type=imp.relationship_type,
                              resolution_status=r.status,source_line=imp.line))
        db.commit()
        # graph for profile context
        rows=db.query(Dependency).filter_by(repository_id=repo_id).all()
        edges=[(path_by_id[d.source_file_id],path_by_id[d.target_file_id],d.relationship_type) for d in rows if d.target_file_id in path_by_id]
        g=build_graph(paths,edges)
        job.stage="generating file profiles"; job.progress=75; db.commit()
        deps_map={}
        for d in rows:
            if d.target_file_id in path_by_id: deps_map.setdefault(d.source_file_id,[]).append(path_by_id[d.target_file_id])
        # two-pass ordering: dependencies profiled before dependents (condensation topo, reversed)
        try:
            import networkx as nx
            cond=nx.condensation(g); ordered=[]
            for cid in reversed(list(nx.topological_sort(cond))):
                ordered.extend(sorted(cond.nodes[cid]["members"]))
        except Exception:
            ordered=sorted(file_objs.keys())
        prov=ai_mod.get_provider()
        expected_tag=f"llm:{prov.name}:{prov.model}:{ai_mod.PROMPT_VERSION}" if prov else None
        supported=[p for p in ordered if p in file_objs and file_objs[p][0].is_supported]
        dep_purposes={}; llm_calls=0
        for idx,path in enumerate(supported, start=1):
            f,it=file_objs[path]
            job.stage=f"ai profiling {idx}/{len(supported)}"; job.progress=75+int(20*idx/max(1,len(supported))); db.commit()
            if f.analysis_status=="failed":
                db.add(FileProfile(file_id=f.id,purpose=None,contribution=None,responsibilities=[],architectural_role=None,evidence=[],profile_version="1.0",generation_method="failed"))
                db.commit(); continue
            if path not in parsed:
                db.add(FileProfile(file_id=f.id,purpose=None,contribution=None,responsibilities=[],architectural_role=None,evidence=[],profile_version="1.0",generation_method="skipped-large"))
                db.commit(); continue
            text=_read(it["abs"]); res=parsed[path]
            dependents=sorted(g.predecessors(path)) if path in g else []
            cached=profile_cache.get(path)
            if cached and expected_tag and cached[0]==f.content_hash and cached[1].generation_method==expected_tag:
                oldp=cached[1]
                prof=ai_mod.FileProfileOut(purpose=oldp.purpose or "",contribution=oldp.contribution or "",responsibilities=oldp.responsibilities or [],
                                           architectural_role=oldp.architectural_role or "Module",
                                           evidence=[ai_mod.Evidence(**e) for e in (oldp.evidence or [])]); method=expected_tag+"-cached"
            elif prov is not None and Settings.AI_MAX_FILES and llm_calls>=Settings.AI_MAX_FILES:
                prof=ai_mod.deterministic_profile(path,f.language,res.symbols,deps_map.get(f.id,[]),_docstring(text) or ai_mod.extract_leading_comment(text,f.language)); method="deterministic-cap"
            else:
                if prov is not None: llm_calls+=1
                prof,method=ai_mod.maybe_llm_profile(path,f.language,text,res.symbols,deps_map.get(f.id,[]),
                    docstring=_docstring(text),dependents=dependents,dep_purposes=dep_purposes,provider=prov)
            dep_purposes[path]=prof.purpose
            db.add(FileProfile(file_id=f.id,purpose=prof.purpose,contribution=prof.contribution,responsibilities=prof.responsibilities,
                               architectural_role=prof.architectural_role,evidence=[e.model_dump() if hasattr(e,"model_dump") else e.__dict__ for e in prof.evidence],
                               profile_version="2.0" if str(method).startswith("llm:") else "1.0",generation_method=method))
            f.analysis_status="completed"
            # chunks (40 lines, 30 stride) with batched embeddings
            lines=text.splitlines(); chunk_specs=[]
            for start in range(0,max(1,len(lines)),30):
                chunk="\n".join(lines[start:start+40])
                if chunk.strip(): chunk_specs.append((chunk,start+1,min(len(lines),start+40)))
                if start+40>=len(lines): break
            for (chunk,sl,el),emb in zip(chunk_specs, ai_mod.embed_texts([c[0] for c in chunk_specs])):
                db.add(CodeChunk(file_id=f.id,content=chunk,start_line=sl,end_line=el,embedding=emb))
            db.commit()
        job.stage="done"; job.progress=100; job.status="completed"; job.completed_at=now(); repo.status="completed"; repo.error=None
        db.commit()
    except Exception as e:
        db.rollback()
        try:
            job=db.query(AnalysisJob).filter_by(id=job_id).first(); repo=db.query(Repository).filter_by(id=repo_id).first()
            if job: job.status="failed"; job.stage="failed"; job.error_details={"error":str(e)}; job.completed_at=now()
            if repo: repo.status="failed"; repo.error=str(e)
            db.commit()
        except Exception: pass
        raise
    finally: db.close()
