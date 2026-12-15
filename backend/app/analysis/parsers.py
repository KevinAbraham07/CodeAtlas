"""Deterministic language parsers. No LLM involved in dependency discovery.
Python: stdlib AST. JS/TS: line-aware lexical extraction (documented deviation
from tree-sitter for Windows/portability; covers ESM, CJS, dynamic, re-exports)."""
import ast, re
from dataclasses import dataclass, field, asdict

@dataclass
class RawImport:
    specifier: str; relationship_type: str = "IMPORTS"; line: int = 1; kind: str = "static"; level: int = 0
@dataclass
class Symbol:
    name: str; kind: str; line: int; end_line: int = 0; exported: bool = False
@dataclass
class ParseResult:
    imports: list = field(default_factory=list); symbols: list = field(default_factory=list)
    external_hint: list = field(default_factory=list); error: str = ""
    def to_dict(self): return {"imports":[asdict(i) for i in self.imports],"symbols":[asdict(s) for s in self.symbols]}

def parse_python(text: str) -> ParseResult:
    r = ParseResult()
    try: tree = ast.parse(text)
    except SyntaxError as e:
        r.error = f"SyntaxError: {e}"; return r
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names: r.imports.append(RawImport(a.name, "IMPORTS", node.lineno, "static", 0))
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            r.imports.append(RawImport(mod, "IMPORTS", node.lineno, "static", node.level))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if getattr(node, "_parent", None) is None: pass
            r.symbols.append(Symbol(node.name, "function", node.lineno, getattr(node,"end_lineno",node.lineno), not node.name.startswith("_")))
        elif isinstance(node, ast.ClassDef):
            r.symbols.append(Symbol(node.name, "class", node.lineno, getattr(node,"end_lineno",node.lineno), not node.name.startswith("_")))
    # top-level / public symbols: mark names assigned at top level
    for node in tree.body:
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)): pass
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name): r.symbols.append(Symbol(t.id,"variable",node.lineno,node.lineno,not t.id.startswith("_")))
    r.symbols = sorted({(s.name,s.kind,s.line):s for s in r.symbols}.values(), key=lambda s:(s.line,s.name))
    return r

# JS/TS patterns
RE_IMPORT_FROM = re.compile(r"""^\s*import\s+(?:type\s+)?(?:[^'\";]*?\s+from\s+)?['\"]([^'\"]+)['\"]""", re.M)
RE_EXPORT_FROM = re.compile(r"""^\s*export\s+(?:type\s+)?(?:\*|\{[^}]*\}|[^'\";]*?)\s+from\s+['\"]([^'\"]+)['\"]""", re.M)
RE_REQUIRE = re.compile(r"""require\(\s*['\"]([^'\"]+)['\"]\s*\)""")
RE_DYNAMIC = re.compile(r"""(?:import|import\s*\(\s*)[\(\s]*['\"]([^'\"]+)['\"]""")
RE_SYMBOL = re.compile(r"""^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:function\*?\s+|class\s+|const\s+|let\s+|var\s+)([A-Za-z_$][\w$]*)""", re.M)
RE_INTERFACE = re.compile(r"""^\s*(?:export\s+)?(?:interface|type|enum)\s+([A-Za-z_$][\w$]*)""", re.M)
RE_EXPORT_LIST = re.compile(r"^\s*export\s+(?:default\s+)?(?:function|class|const|let|var|async\s+function)\s+([A-Za-z_$][\w$]*)", re.M)

def _line_of(text, pos): return text.count("\n", 0, pos)+1

def parse_js_ts(text: str) -> ParseResult:
    r = ParseResult(); seen=set()
    def add(spec, pos, rel, kind="static"):
        key=(spec,rel,_line_of(text,pos))
        if key not in seen: seen.add(key); r.imports.append(RawImport(spec, rel, _line_of(text,pos), kind))
    for m in RE_IMPORT_FROM.finditer(text): add(m.group(1), m.start(), "IMPORTS")
    for m in RE_EXPORT_FROM.finditer(text): add(m.group(1), m.start(), "REEXPORTS")
    for m in RE_REQUIRE.finditer(text): add(m.group(1), m.start(), "IMPORTS")
    for m in RE_DYNAMIC.finditer(text):
        # avoid double-counting static `import ... from 'x'` (no paren) — dynamic requires '('
        seg = text[m.start():m.end()]
        if "(" in seg: add(m.group(1), m.start(), "DYNAMIC_IMPORT", "dynamic")
    exported_names={m.group(1) for m in RE_EXPORT_LIST.finditer(text)}
    for m in RE_SYMBOL.finditer(text):
        name=m.group(1); kind="function" if "function" in m.group(0) else ("class" if "class" in m.group(0) else "variable")
        if name in ("default",): continue
        r.symbols.append(Symbol(name,kind,_line_of(text,m.start()),_line_of(text,m.start()), name in exported_names or m.group(0).strip().startswith("export")))
    for m in RE_INTERFACE.finditer(text):
        name=m.group(1); r.symbols.append(Symbol(name,"interface",_line_of(text,m.start()),_line_of(text,m.start()), "export" in m.group(0)))
    # exports = { A, B as C }
    for m in re.finditer(r"^\s*export\s+\{([^}]*)\}", text, re.M):
        for part in m.group(1).split(","):
            part=part.strip()
            if part:
                name=part.split(" as ")[-1].strip()
                if re.match(r"^[A-Za-z_$][\w$]*$",name): r.symbols.append(Symbol(name,"export",_line_of(text,m.start()),_line_of(text,m.start()),True))
    r.symbols=sorted({(s.name,s.kind,s.line):s for s in r.symbols}.values(), key=lambda s:(s.line,s.name))
    return r

def parse_file(lang: str, text: str) -> ParseResult:
    if lang=="python": return parse_python(text)
    if lang in ("javascript","typescript"): return parse_js_ts(text)
    return ParseResult()
