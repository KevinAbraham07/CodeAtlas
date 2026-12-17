import io, zipfile, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__),".."))
import pytest
from app.analysis.parsers import parse_python, parse_js_ts
from app.analysis.resolver import Resolver
from app.analysis.graph import build_graph, transitive, metrics, impact
from app.analysis.ingestion import safe_extract_zip, validate_github_url, validate_branch
from pathlib import Path

def test_python_parser():
    r=parse_python("import os\nfrom pkg.mod import X\nfrom . import sib\nclass Foo:\n pass\ndef bar(): pass\n")
    specs=[i.specifier for i in r.imports]
    assert "os" in specs and "pkg.mod" in specs
    assert any(i.level==1 for i in r.imports)
    assert {s.name for s in r.symbols} >= {"Foo","bar"}

def test_js_parser():
    src="import React from 'react';\nimport {x} from './foo';\nexport * from './bar';\nconst y=require('./baz');\nconst z=()=>import('./lazy');\nexport function go(){}\n"
    r=parse_js_ts(src); m={(i.specifier,i.relationship_type) for i in r.imports}
    assert ("react","IMPORTS") in m and ("./foo","IMPORTS") in m and ("./bar","REEXPORTS") in m and ("./baz","IMPORTS") in m and ("./lazy","DYNAMIC_IMPORT") in m
    assert "go" in {s.name for s in r.symbols}

def test_ts_parser():
    r=parse_js_ts("import type {T} from './types';\ninterface Foo {}\nexport interface Bar {}\n")
    assert "./types" in [i.specifier for i in r.imports]
    assert {"Foo","Bar"} <= {s.name for s in r.symbols}

def test_resolver_python_and_js():
    paths=["pkg/__init__.py","pkg/mod.py","main.py","src/index.ts","src/foo.ts","src/pages/Home.tsx"]
    rz=Resolver(paths)
    from app.analysis.parsers import RawImport
    assert rz.resolve_python("main.py","pkg.mod").target_path=="pkg/mod.py"
    assert rz.resolve_python("main.py","os").status=="EXTERNAL"
    assert rz.resolve_js("src/pages/Home.tsx","../foo").target_path=="src/foo.ts"
    assert rz.resolve_js("src/index.ts","react").status=="EXTERNAL"
    assert rz.resolve_js("src/index.ts","./missing").status=="UNRESOLVED"
    assert rz.resolve_js("src/index.ts","@/foo").target_path=="src/foo.ts"

def test_graph_and_impact():
    g=build_graph(["a.py","b.py","c.py","d.py"],[("a.py","b.py","IMPORTS"),("b.py","c.py","IMPORTS"),("c.py","a.py","IMPORTS")])
    assert "c.py" in [t["path"] for t in transitive(g,"a.py")]
    assert metrics(g)["has_cycles"] is True
    imp=impact(g,"c.py")
    assert imp["direct_dependents"]==["b.py"] and imp["affected_count"]>=2
    assert 0<=imp["impact_score"]<=1 and imp["explanations"]

def test_zip_traversal(tmp_path):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w") as z: z.writestr("../evil.py","x=1")
    with pytest.raises(ValueError): safe_extract_zip(buf.getvalue(),tmp_path/"out",10**7,10**7,100)

def test_clone_is_noninteractive_and_skips_lfs(monkeypatch, tmp_path):
    import app.analysis.ingestion as ing
    calls = []
    class R:
        returncode = 0; stdout = "abc123\n"; stderr = ""
    def fake_run(cmd, **kw):
        calls.append((cmd, kw))
        return R()
    monkeypatch.setattr(ing.subprocess, "run", fake_run)
    dest = tmp_path / "repo"
    sha = ing.clone_github("https://github.com/owner/repo", "main", dest)
    assert sha == "abc123"
    cmd, kw = calls[0]
    assert "credential.helper=" in cmd
    assert kw["stdin"] == ing.subprocess.DEVNULL
    assert kw["env"]["GIT_TERMINAL_PROMPT"] == "0"
    assert kw["env"]["GIT_LFS_SKIP_SMUDGE"] == "1"
    assert not dest.exists()  # clone_github must not pre-create dest

def test_github_validation():
    assert validate_github_url("https://github.com/owner/repo")==("owner","repo")
    with pytest.raises(ValueError): validate_github_url("https://evil.com/owner/repo")
    with pytest.raises(ValueError): validate_github_url("https://github.com/owner/repo;rm")
    with pytest.raises(ValueError): validate_branch("-evil")
