import posixpath
from dataclasses import dataclass

JS_EXTS = [".ts",".tsx",".mts",".cts",".js",".jsx",".mjs",".cjs",".json"]
PYTHON_STDLIB = None  # computed lazily via sys.stdlib_module_names
import sys
STDLIB = getattr(sys, "stdlib_module_names", set())

@dataclass
class Resolved:
    target_path: str | None; status: str  # RESOLVED|UNRESOLVED|AMBIGUOUS|EXTERNAL|DYNAMIC

class Resolver:
    def __init__(self, paths: list[str]):
        self.paths = set(paths)
        # Python dotted module -> path (handles src/ prefix variants by suffix map)
        self.py_modules = {}  # dotted -> list[path]
        for p in paths:
            if p.endswith(".py"):
                mod = p[:-3].replace("/",".")
                if mod.endswith(".__init__"): mod = mod[:-9]
                self.py_modules.setdefault(mod, []).append(p)
                # also register suffix-stripped variants (src/pkg/mod.py -> pkg.mod)
                parts = mod.split(".")
                for i in range(len(parts)):
                    self.py_modules.setdefault(".".join(parts[i:]), []).append(p)

    # ---- Python ----
    def resolve_python(self, source_path, specifier, level=0):
        if level and level>0:
            # relative: go up level-1 from package dir
            pkg_dir = posixpath.dirname(source_path)
            # if source is __init__.py, its dir is the package itself
            if posixpath.basename(source_path)=="__init__.py":
                base_parts = pkg_dir.split("/") if pkg_dir else []
            else:
                base_parts = pkg_dir.split("/") if pkg_dir else []
                # relative to containing package: level=1 == current package dir
            up = base_parts[: max(0, len(base_parts)-(level-1))] if base_parts else []
            dotted = ".".join(up + ([specifier] if specifier else []))
            cands = self.py_modules.get(dotted, [])
            # dedupe preserve
            uniq = list(dict.fromkeys(cands))
            if len(uniq)==1: return Resolved(uniq[0],"RESOLVED")
            if len(uniq)>1: return Resolved(None,"AMBIGUOUS") if False else Resolved(sorted(uniq)[0],"AMBIGUOUS")
            return Resolved(None,"UNRESOLVED")
        if not specifier: return Resolved(None,"UNRESOLVED")
        top = specifier.split(".")[0]
        cands = self.py_modules.get(specifier, [])
        uniq = list(dict.fromkeys(cands))
        if len(uniq)==1: return Resolved(uniq[0],"RESOLVED")
        if len(uniq)>1:
            # prefer shortest path (most canonical), mark ambiguous with deterministic pick recorded
            return Resolved(sorted(uniq, key=lambda x:(len(x),x))[0],"AMBIGUOUS")
        # try progressively shorter prefixes (from a.b.c import d where d is symbol in a.b)
        parts = specifier.split(".")
        for n in range(len(parts)-1,0,-1):
            c = self.py_modules.get(".".join(parts[:n]),[])
            u=list(dict.fromkeys(c))
            if len(u)==1: return Resolved(u[0],"RESOLVED")
            if len(u)>1: return Resolved(sorted(u,key=lambda x:(len(x),x))[0],"AMBIGUOUS")
        if top in STDLIB: return Resolved(None,"EXTERNAL")
        return Resolved(None,"EXTERNAL")  # non-internal python imports are external packages

    # ---- JS / TS ----
    def _probe(self, base: str):
        """base is posix path without required extension logic."""
        cands=[]
        if base in self.paths: cands.append(base)
        # strip .js/.jsx -> try ts variants
        stem=base
        for ext in JS_EXTS:
            if stem.endswith(ext): stem=stem[:-len(ext)]; break
        for ext in JS_EXTS:
            if stem+ext in self.paths: cands.append(stem+ext)
        for ext in JS_EXTS:
            p=f"{stem}/index{ext}"
            if p in self.paths: cands.append(p)
        return list(dict.fromkeys(cands))

    def resolve_js(self, source_path, specifier, alias_map=None):
        alias_map = alias_map or {"@/*":"/*"}
        if specifier.startswith("."):
            base = posixpath.normpath(posixpath.join(posixpath.dirname(source_path), specifier))
        else:
            base=None
            for pat, repl in alias_map.items():
                if "*" in pat:
                    prefix=pat.split("*")[0]
                    if specifier.startswith(prefix):
                        base = specifier[len(prefix):].lstrip("/")
                        root_part = repl.replace("/*","").strip("/")
                        base = (root_part+"/"+base if root_part else base).strip("/")
                        break
                elif specifier==pat:
                    base=repl.strip("/"); break
            if base is None:
                return Resolved(None,"EXTERNAL")
            base = posixpath.normpath(base) if base else ""
        if base.startswith("../") or base=="..":
            return Resolved(None,"UNRESOLVED")
        cands=[c for c in self._probe(base) if c!=source_path]
        if not cands and not specifier.startswith("."):
            # common convention: @/ maps to src/
            cands=[c for c in self._probe("src/"+base) if c!=source_path]
        if len(cands)==1: return Resolved(cands[0],"RESOLVED")
        if len(cands)>1: return Resolved(sorted(cands)[0],"AMBIGUOUS")
        return Resolved(None,"UNRESOLVED")

    def resolve(self, source_path, lang, imp, alias_map=None):
        spec = imp.specifier
        if imp.kind=="dynamic":
            r = self.resolve_js(source_path, spec, alias_map) if lang in ("javascript","typescript") else Resolved(None,"UNRESOLVED")
            # dynamic unresolved stays DYNAMIC; resolved keeps DYNAMIC status to preserve semantics? spec statuses include DYNAMIC
            return Resolved(r.target_path, "DYNAMIC" if r.target_path else "UNRESOLVED") if r.target_path else Resolved(None,"DYNAMIC")
        if lang=="python": return self.resolve_python(source_path, spec, getattr(imp,"level",0))
        return self.resolve_js(source_path, spec, alias_map)
