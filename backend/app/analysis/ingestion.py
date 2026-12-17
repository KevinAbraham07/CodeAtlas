import fnmatch, hashlib, io, os, posixpath, re, subprocess, zipfile
from pathlib import Path

EXCLUDE_DIRS={".git","node_modules","__pycache__",".venv","venv","dist","build","coverage","vendor",".tox",".mypy_cache",".pytest_cache",".next","target","__pycache__"}
LOCK_FILES={"package-lock.json","yarn.lock","pnpm-lock.yaml","poetry.lock","Pipfile.lock","Cargo.lock","composer.lock"}
EXT_LANG={".py":"python",".js":"javascript",".jsx":"javascript",".mjs":"javascript",".cjs":"javascript",
".ts":"typescript",".tsx":"typescript",".mts":"typescript",".cts":"typescript",
".md":"markdown",".json":"json",".yaml":"yaml",".yml":"yaml",".toml":"toml",".html":"html",".css":"css",".scss":"css"}
SUPPORTED_EXT={".py",".js",".jsx",".mjs",".cjs",".ts",".tsx",".mts",".cts"}
GITHUB_RE=re.compile(r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(\.git)?/?$")
BRANCH_RE=re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-/]*$")

def validate_github_url(url):
    m=GITHUB_RE.match((url or "").strip())
    if not m: raise ValueError("Invalid GitHub URL; expected https://github.com/owner/repo")
    if m.group(1) in (".","..") or m.group(2) in (".",".."): raise ValueError("Invalid GitHub URL")
    return m.group(1), m.group(2)
def validate_branch(b):
    if b is None: return "main"
    if not BRANCH_RE.match(b) or ".." in b or b.startswith("-") or b.startswith("/"): raise ValueError("Invalid branch name")
    return b

def safe_extract_zip(data: bytes, dest: Path, max_upload, max_expanded, max_files):
    if len(data)>max_upload: raise ValueError("Upload exceeds size limit")
    dest.mkdir(parents=True, exist_ok=True)
    total=0; count=0
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        infos=zf.infolist()
        if len(infos)>max_files: raise ValueError("Too many files in archive")
        for info in infos:
            count+=1
            name=info.filename
            if not name or name.endswith("/"): continue
            # traversal / absolute / windows drive / backslash tricks / symlink
            norm=name.replace("\\","/")
            if norm.startswith("/") or re.match(r"^[A-Za-z]:",norm) or ".." in Path(norm).parts:
                raise ValueError(f"Unsafe path in archive: {name}")
            mode=(info.external_attr>>16)&0o170000
            if mode==0o120000: raise ValueError("Symlinks are not allowed in archives")
            total+=info.file_size
            if total>max_expanded: raise ValueError("Expanded archive exceeds size limit")
            target=(dest/norm).resolve()
            if dest.resolve() not in target.parents and target!=dest.resolve(): raise ValueError("Path traversal detected")
            target.parent.mkdir(parents=True,exist_ok=True)
            with zf.open(info) as src, open(target,"wb") as out:
                while True:
                    chunk=src.read(1024*256)
                    if not chunk: break
                    out.write(chunk)
    return count

def _rmtree_robust(p):
    import shutil, stat
    def _onerror(fn, path, exc):
        try: os.chmod(path, stat.S_IWRITE); fn(path)
        except Exception: pass
    shutil.rmtree(p, ignore_errors=False, onerror=_onerror)

def clone_github(url, branch, dest: Path, token=None):
    validate_github_url(url); branch=validate_branch(branch)
    # NOTE: do not pre-create dest — git clone must create it (pre-created/
    # partially-filled dirs caused "already exists and is not empty" failures).
    dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.exists(): _rmtree_robust(dest)
    # Never shell; token passed via env-assisted URL only server-side, never returned/logged to frontend
    clone_url=url if url.endswith(".git") else url+".git"
    if token:
        # insert token for private repos server-side only
        clone_url=clone_url.replace("https://", f"https://x-access-token:{token}@",1)
    # Non-interactive + LFS-skipping clone: private/auth failures must fail fast
    # (never prompt), and LFS smudge filters can hang checkout indefinitely on
    # Windows — we analyse source text, LFS pointer files are sufficient.
    env={**os.environ,"GIT_TERMINAL_PROMPT":"0","GIT_LFS_SKIP_SMUDGE":"1"}
    base=["git","-c","credential.helper=","clone","--depth","1"]
    cmd=base+["--branch",branch,"--",clone_url,str(dest)]
    r=subprocess.run(cmd,capture_output=True,text=True,timeout=180,stdin=subprocess.DEVNULL,env=env)
    if r.returncode!=0:
        # retry without branch (e.g. default branch differs)
        if dest.exists(): _rmtree_robust(dest)
        cmd2=base+["--",clone_url,str(dest)]
        r2=subprocess.run(cmd2,capture_output=True,text=True,timeout=180,stdin=subprocess.DEVNULL,env=env)
        if r2.returncode!=0: raise RuntimeError("GitHub clone failed: "+(r2.stderr[-500:] if r2.stderr else "unknown"))
    # commit sha
    try:
        s=subprocess.run(["git","rev-parse","HEAD"],cwd=str(dest),capture_output=True,text=True,timeout=30)
        return s.stdout.strip() or None
    except Exception: return None

def load_gitignore(root: Path):
    pats=[]
    gi=root/".gitignore"
    if gi.exists():
        for line in gi.read_text(errors="ignore").splitlines():
            line=line.strip()
            if line and not line.startswith("#"): pats.append(line)
    return pats

def is_excluded(rel_posix, gitignore_pats):
    parts=rel_posix.split("/")
    if any(p in EXCLUDE_DIRS for p in parts): return True
    if ".git" in parts: return True
    base=parts[-1]
    if base.endswith(".min.js") or base.endswith(".min.css") or base.endswith(".map"): return True
    for pat in gitignore_pats:
        p=pat.strip("/")
        if fnmatch.fnmatch(rel_posix,p) or fnmatch.fnmatch(rel_posix,p+"/*") or fnmatch.fnmatch(base,p) or any(fnmatch.fnmatch(part,p) for part in parts):
            return True
    return False

def discover(root: Path):
    """Returns list of dicts for indexed files (excludes noise; lock files indexed as supporting, not analysed)."""
    root=root.resolve(); pats=load_gitignore(root); out=[]
    for dirpath,dirnames,filenames in os.walk(root):
        dirnames[:]=[d for d in dirnames if d not in EXCLUDE_DIRS]
        for fn in filenames:
            p=Path(dirpath)/fn
            try: rel=p.relative_to(root).as_posix()
            except Exception: continue
            if is_excluded(rel,pats): continue
            ext=p.suffix.lower()
            lang=EXT_LANG.get(ext,"other")
            is_src=ext in SUPPORTED_EXT
            if p.stat().st_size>2_000_000 and is_src: 
                # still index but mark unsupported-large later
                pass
            is_lock=fn in LOCK_FILES
            out.append({"path":rel,"language":lang,"file_type":"source" if is_src else ("lock" if is_lock else "supporting"),
                        "is_supported":bool(is_src and not is_lock),"size_bytes":p.stat().st_size,"abs":str(p)})
    out.sort(key=lambda x:x["path"])
    return out

def hash_file(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
