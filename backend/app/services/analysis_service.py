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

class AnalysisCancelled(Exception):
    pass

def _check_cancel(db, job):
    db.refresh(job)
    if job.status == "cancelled":
        raise AnalysisCancelled()

def run_analysis(repo_id, job_id):
    db=SessionLocal()
    try:
        repo=db.query(Repository).filter_by(id=repo_id).first()
        job=db.query(AnalysisJob).filter_by(id=job_id).first()
        if not repo or not job: return
        if job.status=="cancelled":  # stopped before/during clone: abort cleanly
            repo.status="failed"; repo.error="Analysis cancelled by user"; db.commit(); return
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
        _check_cancel(db,job)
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
        _check_cancel(db,job)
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
        _check_cancel(db,job)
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
        _check_cancel(db,job)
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
        prov=ai_mod.get_provider() if repo.llm_enabled else None  # per-repo AI consent
        usage_start=ai_mod.usage_snapshot()
        expected_tag=f"llm:{prov.name}:{prov.model}:{ai_mod.PROMPT_VERSION}" if prov else None
        supported=[p for p in ordered if p in file_objs and file_objs[p][0].is_supported]
        dep_purposes={}; llm_calls=0; total=len(supported); done_count=0
        import threading
        stop=threading.Event()
        def _progress():
            nonlocal done_count; done_count+=1
            _check_cancel(db,job)
            job.stage=f"ai profiling {done_count}/{total}"; job.progress=75+int(20*done_count/max(1,total)); db.commit()
        def _chunks(text):
            lines=text.splitlines(); specs=[]
            for start in range(0,max(1,len(lines)),30):
                chunk="\n".join(lines[start:start+40])
                if chunk.strip(): specs.append((chunk,start+1,min(len(lines),start+40)))
                if start+40>=len(lines): break
            return [(c[0],c[1],c[2],emb) for c,emb in zip(specs, ai_mod.embed_texts([c[0] for c in specs], local_only=not repo.llm_enabled))]
        def _persist(path, prof, method, chunks):
            f=file_objs[path][0]
            if prof is None:
                db.add(FileProfile(file_id=f.id,purpose=None,contribution=None,responsibilities=[],architectural_role=None,evidence=[],profile_version="1.0",generation_method=method))
            else:
                dep_purposes[path]=prof.purpose
                db.add(FileProfile(file_id=f.id,purpose=prof.purpose,contribution=prof.contribution,responsibilities=prof.responsibilities,
                                   architectural_role=prof.architectural_role,evidence=[e.model_dump() if hasattr(e,"model_dump") else e.__dict__ for e in prof.evidence],
                                   profile_version="2.0" if str(method).startswith("llm:") else "1.0",generation_method=method))
                f.analysis_status="completed"
            for chunk,sl,el,emb in chunks or []:
                db.add(CodeChunk(file_id=f.id,content=chunk,start_line=sl,end_line=el,embedding=emb))
            db.commit()
        llm_tasks=[]
        for path in supported:
            f,it=file_objs[path]
            if f.analysis_status=="failed":
                _persist(path,None,"failed",[]); _progress(); continue
            if path not in parsed:
                _persist(path,None,"skipped-large",[]); _progress(); continue
            text=_read(it["abs"]); res=parsed[path]
            cached=profile_cache.get(path)
            if cached and expected_tag and cached[0]==f.content_hash and cached[1].generation_method==expected_tag:
                oldp=cached[1]
                prof=ai_mod.FileProfileOut(purpose=oldp.purpose or "",contribution=oldp.contribution or "",responsibilities=oldp.responsibilities or [],
                                           architectural_role=oldp.architectural_role or "Module",
                                           evidence=[ai_mod.Evidence(**e) for e in (oldp.evidence or [])])
                _persist(path,prof,expected_tag+"-cached",_chunks(text)); _progress(); continue
            if prov is not None and Settings.AI_MAX_FILES and llm_calls>=Settings.AI_MAX_FILES:
                prof=ai_mod.deterministic_profile(path,f.language,res.symbols,deps_map.get(f.id,[]),_docstring(text) or ai_mod.extract_leading_comment(text,f.language))
                _persist(path,prof,"deterministic-cap",_chunks(text)); _progress(); continue
            if prov is not None: llm_calls+=1
            llm_tasks.append((path,text,res))
        if llm_tasks:
            from concurrent.futures import ThreadPoolExecutor, as_completed
            def _work(task):
                path,text,res=task; f,it=file_objs[path]
                if stop.is_set():
                    prof=ai_mod.deterministic_profile(path,f.language,res.symbols,deps_map.get(f.id,[]),_docstring(text) or ai_mod.extract_leading_comment(text,f.language))
                    return path,prof,"deterministic-circuit",_chunks(text)
                prof,method=ai_mod.maybe_llm_profile(path,f.language,text,res.symbols,deps_map.get(f.id,[]),
                    docstring=_docstring(text),dependents=sorted(g.predecessors(path)) if path in g else [],
                    dep_purposes=dict(dep_purposes),provider=prov)
                return path,prof,method,_chunks(text)
            consec_fail=0
            ex=ThreadPoolExecutor(max_workers=max(1,Settings.AI_PROFILE_WORKERS))
            try:
                for fut in as_completed([ex.submit(_work,t) for t in llm_tasks]):
                    path,prof,method,chunks=fut.result()
                    _persist(path,prof,method,chunks); _progress()
                    if method=="deterministic-fallback":
                        consec_fail+=1
                        if consec_fail>=5: stop.set()  # circuit breaker: stop burning quota/time, finish deterministically
                    elif str(method).startswith("llm:"):
                        consec_fail=0
            except AnalysisCancelled:
                stop.set(); ex.shutdown(wait=False, cancel_futures=True); raise
            ex.shutdown(wait=True)
        _delta=ai_mod.usage_delta(usage_start)
        repo.llm_calls_total=(repo.llm_calls_total or 0)+_delta["calls"]; repo.llm_tokens_total=(repo.llm_tokens_total or 0)+_delta["tokens"]
        job.stage="done"; job.progress=100; job.status="completed"; job.completed_at=now(); repo.status="completed"; repo.error=None
        db.commit()
    except AnalysisCancelled:
        db.rollback()
        try:
            job=db.query(AnalysisJob).filter_by(id=job_id).first(); repo=db.query(Repository).filter_by(id=repo_id).first()
            if job: job.status="cancelled"; job.stage="cancelled"; job.completed_at=now()
            if repo: repo.status="failed"; repo.error="Analysis cancelled by user"
            db.commit()
        except Exception: pass
        return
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
