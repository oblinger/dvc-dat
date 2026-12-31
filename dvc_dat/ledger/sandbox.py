"""Sandbox mode: a function under a ``db/mount/<prefix>`` row, loaded from the mounted tree, run in a process of its own.

Parent side (``load_sandboxed``, ``run_sandboxed``): the name resolves through
the mounts as of the rev to a file under ``<checkout>/<db/root>``, the checkout
being what discovery reports for the mount's ``db/repo``; no checkout is
``NotEvaluated`` naming the repo. A miss runs at HEAD, clean or dirty;
``clean=True`` asks for a clean checkout at the rev's commit (``fn.check_clean``).
It runs in a fresh process forked for the one call from a warm server, one per
environment (the interpreter): the server is started ``python -I`` (the
standard library, ``site-packages`` and nothing else on its path), imports the
ledger's machinery and no mounted module, never initialises CUDA, and forks a
child per request. The child opens the request's ledger, runs the call,
seals the entry itself and hands back its subject; an exception comes back
with the child's traceback, nothing sealed; the child then exits, so nothing a
body loaded or changed outlives its call. A server idle for ``IDLE_SECONDS`` (600) is retired; the next
call starts a fresh one.

Child side (``worker.py`` drives the server): ``MountFinder``, first on
``sys.meta_path``, loads a mounted prefix from its root, gives the prefix's
ancestors empty namespace packages (their ``__init__`` never runs), and refuses
a module that would resolve inside a mounted repo's checkout but under no mount
(``UnmountedImport``). An audit hook refuses, while a function body (or its
module's load) runs, a read (``open``, ``os.listdir``/``scandir``) outside
the mounted roots, the art store (the dats) and the body's ``path`` folder
(``UntracedRead``), except the import system's own reads of module files and,
while a module from outside the mounts is being imported, its reads in the
interpreter's folders (its bundled data); and a write anywhere but the running
body's ``path`` folder, the dat being produced
(``ConfinedWrite``): ``open``/``os.open`` for writing, every path-changing
``os`` call (mkdir, rename, link, remove, chmod, ...), and through them
``pathlib``, ``shutil``, ``tempfile`` and ``sqlite3``. The ledger's own
writes inside a body (a nested eval's seal, a dat materialised into the art
store) run ``unguarded``. The same hook refuses a host-name lookup or an internet
send (``ConfinedNetwork``), except to a Postgres ledger's own endpoint.
And it refuses process creation (``ConfinedProcess``: ``subprocess``, ``os.system``,
``os.exec*``, ``os.posix_spawn``, ``os.fork``), whose reads and writes it could not see; a body
that needs a tool runs unsandboxed (base mode). The worker's own fork happens in the server, outside the guard.
A nested eval under the running body's own mount runs in-process and its loads count toward its own
entry; one under another mount runs in a fresh child of the server, asked for up the child's
channel. A nested unsandboxed (base-mode) call is refused, ``NotEvaluated`` naming the mount and the
function. An in-process nested eval's code includes a module its
caller loaded first: the worker's ``__import__`` credits every import a body makes, loaded
already or not, with what that module's first import pulled in.

Another ledger from a body: the caller's ``ledgers`` view crosses on the request (``shipped_section``), and
``ledgers.<name>``, ``dat.at("<name>@<rev>")`` and ``dat.load("<name>@<rev>:<value>")`` open that ledger read-only
(``read_only_ledger``), once per child, SQLite or Postgres, after the caller's read guard (shipped by its
import path, ``shipped_read_guard``, imported at the body's first named open); a ``Ref`` or sealed ``Value`` key on another ledger crosses
with its location and opens the same way. Opening one adds its art store to ``STATE.reads``, its database to
``STATE.foreign`` (a ``sqlite3.connect`` there passes only as ``mode=ro``) and its endpoint to the network hook's.
What a read must place (a ``Dat``'s folder, bytes fetched from the value's store) goes to a folder of the child's, gone
with it (``ReadOnlyArt``). A value or a run read is a ``foreign:`` item (``trace.note_read``); a raw row is untracked. The
handle writes nothing: ``Transaction`` refuses it (``ConfinedWrite``), its database connections are read-only, and
``rev.run`` on it is a lookup, a miss ``ConfinedWrite``, since a run there would write there. ``Ledger(<location>)`` in a
body is still ``ConfinedWrite`` at its open: a store it opens may write. Not closed: a body holding psycopg can connect to
a Postgres endpoint the network hook passes and, with write rights on that login, write through its own connection.

A dat's run function under a mount (an ``Fn`` of kind ``"dat"``)
runs through the same call: its keys are the spec, expanded in the parent, and the
caller's dat world (its dat folders, art folder and index, readable in the child)
crosses the pipe beside them; in the child ``run_here`` imports the function from
the mounts, creates the dat in its work folder and runs it (``_execute``), the body
confined as a ledger function's, the dat world's index writes its own machinery.

The ``code`` item: exactly the modules the run loaded
(beside the function's ``Code``), hashed with the mount rows into ``db/code/<hash 16>``; the
``fn`` item beside it is the function's dotted name. A mounted module (and
the static import closure of the function's module), and a mounted file the body
read, through the namespace (a spec, a literal: ``note_read``) or by opening it (a config), is ``relpath -> sha256`` of
the file as read; a third-party one is ``dist:<name> -> <version>:<sha256 of its
RECORD>`` when its distribution has a ``RECORD``, else ``py:<path under its
sys.path entry> -> sha256`` of the file (the standard library, an editable
source). dvc-dat and what the server holds before the fork (the standard
library pieces the ledger uses, pyyaml) are infrastructure, like dvc-dat.
A lookup re-hashes exactly those as they are now: a mounted file on disk
(whatever commit the rev's ``db/repo/<repo> db/commit`` row names), a third-party one as
installed. Any byte changed in a loaded module is a different entry.
``fn.code.subject`` before any run is the static closure.
"""

from __future__ import annotations

import ast
import atexit
import dataclasses
import functools
import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import inspect
import os
import pickle
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import warnings
from pathlib import Path
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any, Dict, Iterator, List, Optional, Set, Tuple
from urllib.parse import unquote

from .codec import sha256
from .env import Env, current_env, platform_items
from .errors import ConfinedNetwork, ConfinedProcess, ConfinedWrite, NotEvaluated, UnmountedImport, UntracedRead
from .code import Code
from . import hooks
from .backends import CACHE_ENV
from .named import shipped_body_guards, shipped_read_guard, shipped_section
from .fn import (REDUCE_PARAMS, Fn, alias_reads, attach_run, drop_work, fn_mark, fn_mark_in_source, mounted_name,
                 mounts_at, mounts_hash, path_template, reduce_args, run_trace, save_run, seal_entry, wrap_result)

if TYPE_CHECKING:
    from .rev import Rev

IN_WORKER = False


# -- resolution through the mounts -----------------------------------------------------------------

class Mount:
    def __init__(self, prefix: str, root: str, repo: str, checkout: Path, salt: Optional[str] = None) -> None:
        self.prefix, self.root, self.repo, self.checkout, self.salt = prefix, root, repo, Path(checkout), salt

    @property
    def path(self) -> Path:
        return self.checkout / self.root

    def file_of(self, dotted: str) -> Optional[Tuple[Path, bool]]:
        """``(file, is_package)`` of a dotted module under this mount, or ``None``."""
        if dotted == self.prefix:
            rest: List[str] = []
        elif dotted.startswith(self.prefix + "."):
            rest = dotted[len(self.prefix) + 1:].split(".")
        else:
            return None
        base = self.path.joinpath(*rest)
        if (base / "__init__.py").is_file():
            return base / "__init__.py", True
        if base.with_suffix(".py").is_file() and rest:
            return base.with_suffix(".py"), False
        return None


def mounts_for(rev: "Rev", env: Env) -> Tuple[List[Mount], Dict[str, Dict[str, str]]]:
    rows = mounts_at(rev)
    out = []
    for prefix, info in rows.items():
        code = env.code.get(info.get("repo", ""))
        if code is not None and code.path is not None:
            out.append(Mount(prefix, info["root"], info["repo"], code.path, info.get("salt")))
    return out, rows


def _mount_of(mounts: List[Mount], dotted: str) -> Optional[Mount]:
    best = None
    for m in mounts:
        if (dotted == m.prefix or dotted.startswith(m.prefix + ".")) and (best is None or len(m.prefix) > len(best.prefix)):
            best = m
    return best


def file_sha(checkout: Path, rel: str) -> str:
    """sha256 of a mounted file as it is on disk now (``<missing>`` when it is gone)."""
    p = checkout / rel
    return sha256(p.read_bytes()) if p.is_file() else "<missing>"


def _imports(path: Path, dotted: str, is_pkg: bool) -> Set[str]:
    try:
        tree = ast.parse(path.read_text())
    except (OSError, SyntaxError):
        return set()
    pkg = dotted if is_pkg else dotted.rpartition(".")[0]
    out: Set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                parts = a.name.split(".")
                out.update(".".join(parts[:i]) for i in range(1, len(parts) + 1))
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = pkg.split(".")
                base = base[: len(base) - (node.level - 1)] if node.level > 1 else base
                mod = ".".join(base + ([node.module] if node.module else []))
            else:
                mod = node.module or ""
            if mod:
                out.add(mod)
                out.update(f"{mod}.{a.name}" for a in node.names)
    return out


def _scoped_imports(path: Path, dotted: str, is_pkg: bool, func: Optional[str]) -> Set[str]:
    """The imports a module runs on load (module and class bodies), plus those in the body of ``func``."""
    try:
        tree = ast.parse(path.read_text())
    except (OSError, SyntaxError):
        return set()
    out: Set[str] = set()

    def visit(node: Any) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node is tree and child.name == func:
                    for n in ast.walk(child):
                        if isinstance(n, (ast.Import, ast.ImportFrom)):
                            out.update(_imports_of_node(n, dotted, is_pkg))
                continue
            if isinstance(child, (ast.Import, ast.ImportFrom)):
                out.update(_imports_of_node(child, dotted, is_pkg))
            visit(child)
    visit(tree)
    return out


def _imports_of_node(node: Any, dotted: str, is_pkg: bool) -> Set[str]:
    pkg = dotted if is_pkg else dotted.rpartition(".")[0]
    out: Set[str] = set()
    if isinstance(node, ast.Import):
        for a in node.names:
            parts = a.name.split(".")
            out.update(".".join(parts[:i]) for i in range(1, len(parts) + 1))
    else:
        if node.level:
            base = pkg.split(".")
            base = base[: len(base) - (node.level - 1)] if node.level > 1 else base
            mod = ".".join(base + ([node.module] if node.module else []))
        else:
            mod = node.module or ""
        if mod:
            out.add(mod)
            out.update(f"{mod}.{a.name}" for a in node.names)
    return out


def check_mounted_imports(mounts: List[Mount], modname: str, func: str) -> None:
    """At load (``rev.ns.load``): ``UnmountedImport`` when the function's module, or a mounted module it
    reaches on load, imports a repo module under no mount. The worker's finder still checks at run time."""
    todo: List[Tuple[str, Optional[str]]] = [(modname, func)]
    seen: Set[str] = set()
    while todo:
        d, fname = todo.pop()
        if d in seen:
            continue
        seen.add(d)
        m = _mount_of(mounts, d)
        f = m.file_of(d) if m is not None else None
        if f is None:
            continue
        for imp in sorted(_scoped_imports(f[0], d, f[1], fname)):
            if _mount_of(mounts, imp) is not None:
                todo.append((imp, None))
                continue
            if any(mm.prefix.startswith(imp + ".") for mm in mounts):
                continue
            for mm in mounts:
                base = mm.checkout.joinpath(*imp.split("."))
                if base.with_suffix(".py").is_file() or (base / "__init__.py").is_file():
                    raise UnmountedImport(f"{imp} from {d}; mount it or move it")


def closure(mounts: List[Mount], start: List[str]) -> Dict[str, Tuple[Mount, Path]]:
    """Every mounted module reachable from ``start`` (dotted names) by import statements."""
    seen: Dict[str, Tuple[Mount, Path]] = {}
    todo = list(start)
    while todo:
        d = todo.pop()
        if d in seen:
            continue
        m = _mount_of(mounts, d)
        if m is None:
            continue
        f = m.file_of(d)
        if f is None:
            continue
        seen[d] = (m, f[0])
        todo.extend(_imports(f[0], d, f[1]))
    return seen


def static_closure(root: Path, start: str, within: Path) -> Dict[str, Path]:
    """Unsandboxed: every module under ``within`` reachable from ``start`` by import statements,
    resolving a dotted name under ``root`` (the ``sys.path`` entry the start module was imported from)."""
    within = Path(os.path.realpath(within))
    seen: Dict[str, Path] = {}
    todo = [start]
    while todo:
        d = todo.pop()
        if d in seen:
            continue
        base = Path(root).joinpath(*d.split("."))
        f, pkg = (base / "__init__.py", True) if (base / "__init__.py").is_file() else (base.with_suffix(".py"), False)
        if not f.is_file() or not os.path.realpath(f).startswith(str(within) + os.sep):
            continue
        seen[d] = f
        todo.extend(_imports(f, d, pkg))
    return seen


def module_shas(mods: Dict[str, Tuple[Mount, Path]]) -> Dict[str, str]:
    """``relpath -> sha256`` of mounted modules, the bytes on disk: what a run reads, what a lookup
    compares (a sandboxed entry is its modules' bytes, whatever commit a rev names)."""
    out = {}
    for _d, (m, path) in mods.items():
        rel = path.relative_to(m.checkout).as_posix()
        out[rel] = file_sha(m.checkout, rel)
    return dict(sorted(out.items()))


# -- third-party modules: by distribution RECORD, else by file bytes ------------------------------------

_SHAS: Dict[Tuple[str, int, int], str] = {}
_DISTS: Optional[Dict[Tuple[str, str], Tuple[str, str]]] = None


def _bytes_sha(path: str) -> str:
    """sha256 of a file, cached by (path, mtime, size); ``<missing>`` when it is not there."""
    try:
        st = os.stat(path)
    except OSError:
        return "<missing>"
    key = (path, st.st_mtime_ns, st.st_size)
    if key not in _SHAS:
        with open(path, "rb") as f:
            _SHAS[key] = sha256(f.read())
    return _SHAS[key]


def _path_roots() -> List[str]:
    """``sys.path`` folders, real, longest first (the innermost entry holding a file names it)."""
    roots = {os.path.realpath(p) for p in sys.path if p and os.path.isdir(p)}
    return sorted(roots, key=len, reverse=True)


def _dist_record(dist: Any) -> Optional[str]:
    text = dist.read_text("RECORD")
    return None if text is None else f"{dist.version}:{sha256(text.encode())}"


def _dist_map() -> Dict[Tuple[str, str], Tuple[str, str]]:
    """``(site folder, top-level name) -> (dist:<name>, <version>:<RECORD sha>)`` for every installed
    distribution whose ``RECORD`` lists its files (an editable install lists none of its sources)."""
    global _DISTS
    if _DISTS is None:
        import importlib.metadata as md

        out: Dict[Tuple[str, str], Tuple[str, str]] = {}
        for dist in md.distributions():
            try:
                rec = _dist_record(dist)
                files = dist.files or []
                site = os.path.realpath(str(dist.locate_file("")))
            except Exception:                   # a broken install names nothing
                continue
            name = re.sub(r"[-_.]+", "-", (dist.metadata["Name"] or "")).lower()
            if rec is None or not name:
                continue
            for f in files:
                top = f.parts[0] if f.parts else ""
                if top and top != ".." and not top.endswith((".dist-info", ".data", ".pth")) \
                        and top != "__pycache__":
                    out.setdefault((site, top), (f"dist:{name}", rec))
        _DISTS = out
    return _DISTS


def third_party_items(names: Set[str]) -> Dict[str, str]:
    """The ``code`` item's entries for the non-mounted modules ``names`` (dvc-dat itself excluded)."""
    roots = _path_roots()
    dists = _dist_map()
    out: Dict[str, str] = {}
    for name in sorted(names):
        if name == "dvc_dat" or name.startswith("dvc_dat.") or _mount_of(STATE.mounts, name) is not None:
            continue
        f = getattr(sys.modules.get(name), "__file__", None)
        if not f:
            continue                            # built in, frozen, a namespace: the interpreter's
        real = os.path.realpath(f)
        root = next((r for r in roots if real.startswith(r + os.sep)), None)
        if root is None:
            continue
        rel = Path(os.path.relpath(real, root)).as_posix()
        hit = dists.get((root, rel.split("/")[0]))
        if hit is not None:
            out[hit[0]] = hit[1]
        else:
            out["py:" + rel] = _bytes_sha(real)
    return out


def third_party_now(key: str) -> str:
    """A recorded third-party item's value as installed now (``<missing>`` when it is gone)."""
    if key.startswith("dist:"):
        import importlib.metadata as md

        try:
            rec = _dist_record(md.distribution(key[len("dist:"):]))
        except md.PackageNotFoundError:
            return "<missing>"
        return rec or "<missing>"
    rel = key[len("py:"):]
    for root in [p for p in sys.path if p and os.path.isdir(p)]:
        p = os.path.join(root, rel)
        if os.path.isfile(p):
            return _bytes_sha(os.path.realpath(p))
    return "<missing>"


def _signature(fdef: ast.FunctionDef, name: str) -> Tuple[inspect.Signature, bool, Optional[str], str]:
    a = fdef.args
    params = []
    pos = a.posonlyargs + a.args
    defaults = [None] * (len(pos) - len(a.defaults)) + list(a.defaults)

    def default(node: Any) -> Any:
        if node is None:
            return inspect.Parameter.empty
        try:
            return ast.literal_eval(node)
        except ValueError:
            return ast.unparse(node)

    def ann(node: Any) -> Any:
        return inspect.Parameter.empty if node is None else ast.unparse(node)
    for arg, d in zip(pos, defaults):
        params.append(inspect.Parameter(arg.arg, inspect.Parameter.POSITIONAL_OR_KEYWORD, default=default(d),
                                        annotation=ann(arg.annotation)))
    for arg, d in zip(a.kwonlyargs, a.kw_defaults):
        params.append(inspect.Parameter(arg.arg, inspect.Parameter.KEYWORD_ONLY, default=default(d),
                                        annotation=ann(arg.annotation)))
    if a.kwarg is not None:
        params.append(inspect.Parameter(a.kwarg.arg, inspect.Parameter.VAR_KEYWORD))
    if not params or params[0].kind is not inspect.Parameter.POSITIONAL_OR_KEYWORD:
        raise TypeError(f"{name!r}: a revision function takes the Rev as its first parameter")
    rest = params[1:]
    folder = next((p for p in rest if p.name == "path"), None)
    keep = [p for p in rest if p.name != "path"]
    template = path_template(folder.default) if folder is not None else None
    returns = ast.unparse(fdef.returns) if fdef.returns is not None else ""
    return inspect.Signature(keep), folder is not None, template, returns


def load_sandboxed(rev: "Rev", name: str, prefix: str, info: Dict[str, str]) -> Fn:
    plain = rev._plain()
    env = current_env()
    repo = info.get("repo")
    code = env.code.get(repo or "")
    if code is None or code.path is None:
        raise NotEvaluated(f"{name!r} is under the mount {prefix!r} of repo {repo!r}, which has no checkout in "
                           "this environment")
    mounts, _rows = mounts_for(plain, env)
    m = _mount_of(mounts, name)
    assert m is not None
    modname, _, attr_name = name.rpartition(".")
    f = m.file_of(modname)
    if f is None:
        raise ImportError(f"{name!r}: no module {modname!r} under {m.path}")
    with unguarded():                               # the ledger's own reads, also inside a sandboxed body
        tree = ast.parse(f[0].read_text())
        fdef = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == attr_name), None)
        if fdef is None:
            raise ImportError(f"{name!r}: no function {attr_name!r} in {f[0]}")
        mark = fn_mark_in_source(tree, fdef)     # @dat.fn, read off the source
        if mark is not None:
            sig, takes_path, template, returns = _signature(fdef, name)
        else:                                       # a dat's run function: its keys are a spec
            sig, takes_path, template, returns = inspect.Signature(), True, None, ""
        check_mounted_imports(mounts, modname, attr_name)
        mods = module_shas(closure(mounts, [modname]))
    return Fn(name=mounted_name(name), module=f[0],
              mount=m.prefix, signature=sig, env=Env(env.code, env.platform, mounts_hash(plain), env.record),
              code=mounted_code(plain, env, m, modname, mods),
              _rev=rev, _takes_path=takes_path, _template=template, _returns=returns,
              _info={"repo": m.repo, "prefix": m.prefix, "modname": modname, "attr": attr_name},
              kind="ledger" if mark is not None else "dat",
              reproducible=mark.reproducible if mark is not None else None,
              reducer=mark.reduce if mark is not None else False)


def mounted_code(plain: "Rev", env: Env, m: Mount, modname: str, mods: Dict[str, str]) -> Code:
    """A mounted function's ``Code``: the mount at the version its root package declares.

    ``modules`` are the files the loader walks, relative to the repo root, each by its sha256: the
    function's static closure plus the packages Python imports on the way to it, from the mount's
    root down; hashed with the mount rows."""
    from .code import identity_hash, lock_of, mounted_version

    files = dict(mods)
    parts = modname.split(".")
    with unguarded():                       # the ledger's own reads, also inside a sandboxed body
        for i in range(len(m.prefix.split(".")), len(parts)):
            f = m.file_of(".".join(parts[:i]))
            if f is not None and f[1]:
                rel = f[0].relative_to(m.checkout).as_posix()
                files.setdefault(rel, file_sha(m.checkout, rel))
    mh = mounts_hash(plain)
    attr = root_version(plain, env, m.prefix)
    with unguarded():
        version = mounted_version(attr, m.checkout, sorted(files), identity_hash(files, mh))
        lock = lock_of(m.checkout)
    co = env.code.get(m.repo)
    mounts = {p: {"repo": r["repo"], "root": r["root"]} for p, r in mounts_at(plain).items() if "repo" in r}
    return Code({"modules": files, "mounts_hash": mh, "mounts": mounts,
                 "commit": co.commit if co is not None else None,
                 "lock": lock, "sandboxed": True, "version": version,
                 "package": m.prefix if attr is not None and version == str(attr) else None}, unit=m.prefix)


def root_version(plain: "Rev", env: Env, prefix: str) -> Optional[str]:
    """The mounted root package's ``__version__``, read after importing it the way a run does: in a
    forked child of the warm server, confined, leaving nothing imported here. A worker asks the server for such a
    child too, unless its body has the root loaded already: importing the root in the worker and dropping what that
    added would have the body load ``numpy`` (any C extension) a second time, which breaks it, and keeping it would
    hide from the run's ``code`` what the body loads itself.
    On a ledger read by name: ``None``, since nothing runs there and its mount may be none of this run's."""
    if plain.ledger.read_only:
        return None
    if not IN_WORKER:
        return _server().version(plain, prefix, env)
    if prefix in sys.modules:
        return _declared(sys.modules[prefix])
    assert _UPSTREAM is not None                    # set in every child before it serves (``_fork_call``)
    with unguarded():
        return _UPSTREAM.version(plain, prefix, env)


def _declared(root: Any) -> Optional[str]:
    v = getattr(root, "__version__", None)
    return None if v is None else str(v)


def import_version(prefix: str) -> Optional[str]:
    """In a child forked for this alone: import ``prefix`` through the mounts, confined, and read
    ``__version__``. What the import added stays loaded, and goes with the child."""
    old = STATE.guard
    STATE.guard = True
    try:
        return _declared(importlib.import_module(prefix))
    finally:
        STATE.guard = old


def sandbox_code_at(rev: "Rev", name: str, modules: Dict[str, str]) -> Optional[str]:
    """The ``code`` subject the recorded modules hash to at ``rev`` (memo only: nothing loads or runs)."""
    plain = rev._plain()
    env = current_env()
    mounts, _rows = mounts_for(plain, env)
    m = _mount_of(mounts, name)
    if m is None:
        return None
    now = {rel: third_party_now(rel) if rel.startswith(("dist:", "py:")) else file_sha(m.checkout, rel)
           for rel in modules}
    from .code import identity_hash

    return "db/code/" + identity_hash(now, mounts_hash(plain))[:16]


def run_sandboxed(fn: Fn, plain: "Rev", kw: Dict[str, Any], enc: str, save: Any,
                  name: Optional[str] = None, reduce: Optional[Tuple[str, str]] = None) -> Any:
    """A miss: at HEAD, clean or dirty; the ``code`` item records the bytes it loaded.

    ``save`` and ``reduce`` as ``Fn._run_base``'s. Into a ``Transaction`` (open here, in the parent), the worker runs
    a draft and the parent saves it, since the transaction cannot cross the pipe. A reduce step ships its ``db/keys``
    (``enc``) and rows, its ``accs`` and ``more`` by subject."""
    env = current_env()
    if fn._info["repo"] not in env.code:
        raise NotEvaluated(f"{fn.name}: repo {fn._info['repo']!r} has no checkout in this environment")
    server: Any
    if IN_WORKER:
        running = STATE.frames[-1].mount if STATE.frames else None
        if running is None or running == fn._info["prefix"] or _UPSTREAM is None:
            return run_here(fn, plain, kw, enc, save, name, reduce)     # nested under its own mount: in-process
        server = _UPSTREAM                          # under another mount: a fresh child of the server
    else:
        server = _server()
    step = None if reduce is None else {"enc": enc, "rows": list(reduce)}
    if save is True or save is False:
        return server.call(fn, plain, kw, save, env, step)
    draft = server.call(fn, plain, kw, False, env, step)
    run = draft.__dict__.get("_run")
    if run is None:
        raise TypeError(f"{fn.name} returned a {type(draft).__name__} sealed by v.seal(); run seals its own "
                        "result, so return it unsealed")
    save_run(save, draft, run, name)
    return draft


# -- the worker's own machinery -----------------------------------------------------------------------

class _Frame:
    """One running body: the modules present when it started, those a nested body claimed, the modules it
    imported (``requested``, loaded already or not), and the mounted files it read (``relpath -> sha256``)."""

    def __init__(self, mount: Optional[str] = None) -> None:
        self.mount = mount
        self.before: Set[str] = set(sys.modules)
        self.claimed: Set[str] = set()
        self.requested: Set[str] = set()
        self.loaded: Set[str] = set()
        self.read: Dict[str, str] = {}


#: In the worker: each module's first import, the modules it added to ``sys.modules`` (what it pulled in),
#: so a later body importing it again is credited with those too.
_PULLED: Dict[str, Set[str]] = {}
_REAL_IMPORT: Any = None
_REAL_IMPORT_MODULE: Any = None


def _credit(names: List[str], before: Optional[Set[str]]) -> None:
    """``names`` were imported by the running body; ``before`` the modules present before a first load.

    One import statement can load several modules of a chain (``import a.b`` loads ``a``, then ``a.b``), each
    placed in ``sys.modules`` before its own code runs, so the order of ``sys.modules`` splits what was added:
    a module pulled in what was added after it and before the next module of the chain, never that next module
    or what it pulled (a package is not credited with a sibling submodule its first import loaded, so
    a nested body importing the package is not credited with its caller's module). An import nested in a
    module's own code was credited first, by its own call: ``setdefault`` keeps that."""
    if before is not None:
        added = [n for n in list(sys.modules) if n not in before]
        chain = set(names)
        for i, n in enumerate(added):
            if n in _PULLED:
                continue
            pulled: Set[str] = set()
            for m in added[i + 1:]:
                if m in chain:
                    break
                pulled.add(m)
            _PULLED[n] = pulled
    if STATE.frames and not STATE.machinery:        # an import the ledger's own work makes (a guard's) is not the body's
        STATE.frames[-1].requested.update(n for n in names if n in sys.modules)


def _absolute(name: str, globals: Any, level: int) -> str:
    if level <= 0:
        return name
    g = globals or {}
    package = g.get("__package__")
    if package is None:
        package = g.get("__name__", "") if "__path__" in g else g.get("__name__", "").rpartition(".")[0]
    try:
        return importlib.util.resolve_name("." * level + name, package)
    except (ImportError, ValueError):
        return name


def _tracking_import(name: str, globals: Any = None, locals: Any = None, fromlist: Any = (), level: int = 0) -> Any:
    """``builtins.__import__`` in the worker: an import statement in a body is credited to it even when
    the module is loaded already (a nested body importing what its caller loaded)."""
    if not STATE.frames:
        return _REAL_IMPORT(name, globals, locals, fromlist, level)
    full = _absolute(name, globals, level)
    before = None if full in sys.modules else set(sys.modules)
    mod = _REAL_IMPORT(name, globals, locals, fromlist, level)
    parts = full.split(".") if full else []
    names = [".".join(parts[:i]) for i in range(1, len(parts) + 1)]
    names += [f"{full}.{a}" for a in (fromlist or ()) if isinstance(a, str) and a != "*"]
    _credit(names, before)
    return mod


def _tracking_import_module(name: str, package: Optional[str] = None) -> Any:
    """``importlib.import_module`` in the worker, credited as ``_tracking_import``."""
    if not STATE.frames:
        return _REAL_IMPORT_MODULE(name, package)
    full = importlib.util.resolve_name(name, package) if name.startswith(".") else name
    before = None if full in sys.modules else set(sys.modules)
    mod = _REAL_IMPORT_MODULE(name, package)
    parts = full.split(".")
    _credit([".".join(parts[:i]) for i in range(1, len(parts) + 1)], before)
    return mod


def _pulled(names: Set[str], base: Set[str]) -> Set[str]:
    """``names`` and every module their first imports pulled in, transitively, outside ``base``."""
    out: Set[str] = set()
    todo = [n for n in names if n not in base]
    while todo:
        n = todo.pop()
        if n in out:
            continue
        out.add(n)
        todo.extend(m for m in _PULLED.get(n, ()) if m not in base and m not in out)
    return out


def note_read(checkout: Path, f: Path) -> None:
    """A mounted file the running body read through the namespace (a spec, a literal): part of its ``code``
    item by its bytes, as a module it imports is, so an edit to it is a miss, never a stale hit."""
    if STATE.frames:
        rel = f.relative_to(checkout).as_posix()
        STATE.frames[-1].read[rel] = file_sha(checkout, rel)


class _State:
    mounts: List[Mount] = []
    frames: List[_Frame] = []
    guard = False
    machinery = 0                                   # depth of ``unguarded``: the ledger's own work, not the body's
    reads: List[str] = []                           # the mounted roots and the art store (the dats)
    importable: List[str] = []                      # sys.path and the mounts: where the import system reads
    interpreter: List[str] = []                     # where an unmounted module's own import may read
    works: List[Optional[str]] = []                 # the path folder of each running body, innermost last
    store: str = ""                                 # the ledger's own database file (a folder ledger)
    foreign: Set[str] = set()                       # the database files of ledgers opened read-only
    overlays: List[Path] = []                       # where those ledgers' reads placed what they had to
    hosts: Set[str] = set()                         # the ledger's own endpoint, by name and by address
    addrs: Set[Tuple[str, int]] = set()


STATE = _State()


@contextmanager
def unguarded() -> Iterator[None]:
    """The ledger's own machinery inside a body (a nested eval, a dat materialised into the art store):
    its reads and writes are the view's, not the function's, so the open hook stands aside for it."""
    old = STATE.guard
    STATE.guard = False
    STATE.machinery += 1
    try:
        yield
    finally:
        STATE.machinery -= 1
        STATE.guard = old


def _importer() -> str:
    for fr in inspect.stack()[2:]:
        name = fr.frame.f_globals.get("__name__", "")
        if not name.startswith(("importlib", "dvc_dat.ledger.sandbox")) and name != "<frozen importlib._bootstrap>":
            return name
    return "?"


class MountFinder(importlib.abc.MetaPathFinder):
    """The worker's finder: ``STATE.mounts``, a repo module under no mount refused. Given ``mounts``,
    the in-process finder of ``import_mounted``: those mounts, nothing refused."""

    def __init__(self, mounts: Optional[List[Mount]] = None) -> None:
        self.mounts = mounts

    def find_spec(self, fullname: str, path: Any = None, target: Any = None) -> Any:
        mounts = STATE.mounts if self.mounts is None else self.mounts
        m = _mount_of(mounts, fullname)
        if m is not None:
            f = m.file_of(fullname)
            if f is None:
                d = m.path.joinpath(*fullname[len(m.prefix):].lstrip(".").split(".")) \
                    if fullname != m.prefix else m.path
                if not d.is_dir():
                    return None
                spec = importlib.machinery.ModuleSpec(fullname, None, is_package=True)
                spec.submodule_search_locations = [str(d)]    # a root with no __init__.py: a namespace
                return spec
            loader = importlib.machinery.SourceFileLoader(fullname, str(f[0]))
            return importlib.util.spec_from_file_location(
                fullname, str(f[0]), loader=loader,
                submodule_search_locations=[str(f[0].parent)] if f[1] else None)
        if any(mm.prefix.startswith(fullname + ".") for mm in mounts):
            spec = importlib.machinery.ModuleSpec(fullname, None, is_package=True)
            spec.submodule_search_locations = []
            return spec
        if self.mounts is not None:
            return None
        parts = fullname.split(".")
        for mm in STATE.mounts:
            base = mm.checkout.joinpath(*parts)
            if (base.with_suffix(".py").is_file() or (base / "__init__.py").is_file()
                    or (mm.checkout / parts[0]).is_dir() and len(parts) > 1 and base.exists()):
                raise UnmountedImport(f"{fullname} from {_importer()}; mount it or move it")
        return None


@contextmanager
def _mounted_imports(mounts: List[Mount]) -> Iterator[None]:
    finder = MountFinder(mounts)
    sys.meta_path.insert(0, finder)
    try:
        yield
    finally:
        sys.meta_path.remove(finder)


def import_mounted(fn: Fn) -> Any:
    """A mounted dat's run function imported in this process, for a plain ``Dat.ns`` run in a ledger
    project (nothing memoised, nothing confined, as ``Dat.ns`` always ran): its module loaded from the
    mounts as of ``fn``'s rev, which stay importable while it runs."""
    mounts, _rows = mounts_for(fn._rev._plain(), current_env())
    with _mounted_imports(mounts):
        func = getattr(importlib.import_module(fn._info["modname"]), fn._info["attr"])

    @functools.wraps(func)
    def call(*args: Any, **kwargs: Any) -> Any:
        with _mounted_imports(mounts):
            return func(*args, **kwargs)
    return call


def _interpreter_roots() -> List[str]:
    """The interpreter's own folders: the prefixes, the standard library and ``site-packages``."""
    import sysconfig

    roots = {sys.prefix, sys.base_prefix, sys.exec_prefix}
    for k in ("stdlib", "platstdlib", "purelib", "platlib"):
        p = sysconfig.get_paths().get(k)
        if p:
            roots.add(p)
    return [os.path.realpath(r) for r in roots]


def _under(p: str, roots: List[str]) -> bool:
    return any(p == r or p.startswith(r + os.sep) for r in roots)


_NET_NAME = ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr", "socket.getnameinfo")
_NET_SEND = ("socket.connect", "socket.sendto", "socket.sendmsg")


def _ledger_endpoints(path: Any) -> Tuple[Set[str], Set[Tuple[str, int]]]:
    """The hosts and ``(address, port)`` pairs a Postgres ledger's DSN names (none for a folder ledger)."""
    from urllib.parse import urlsplit

    text = str(path)
    if not text.startswith(("postgres://", "postgresql://")):
        return set(), set()
    netloc = re.split(r"[/?]", text.partition("://")[2], maxsplit=1)[0].rpartition("@")[2]
    hosts, addrs = set(), set()
    for part in netloc.split(","):
        u = urlsplit("//" + part)
        host, port = u.hostname or "localhost", u.port or 5432
        hosts.add(host)
        try:
            for info in socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP):
                addrs.add((str(info[4][0]), int(info[4][1])))
        except OSError:
            pass                                    # unresolvable now: the ledger itself will say so
    return hosts, addrs


def _network(event: str, args: Any) -> None:
    if event in _NET_NAME:
        host = args[0]
        host = host[0] if event == "socket.getnameinfo" and isinstance(host, tuple) else host
        if isinstance(host, bytes):
            host = host.decode(errors="replace")
        if host is not None and host not in STATE.hosts and not any(host == a for a, _p in STATE.addrs):
            raise ConfinedNetwork(f"{host}: a sandboxed function does not use the network")
        return
    sock, addr = args[0], args[1]
    if getattr(sock, "family", None) not in (socket.AF_INET, socket.AF_INET6) or not isinstance(addr, tuple):
        return                                      # a local (AF_UNIX) socket is not the network
    if (str(addr[0]), int(addr[1])) not in STATE.addrs:
        raise ConfinedNetwork(f"{addr[0]}:{addr[1]}: a sandboxed function does not use the network")


# process creation: what a child reads and writes is beyond this hook. The worker's own fork is the
# server's, outside the guard.
_PROCESS = frozenset({"subprocess.Popen", "os.exec", "os.posix_spawn", "os.fork", "os.system"})
_OS_READS = ("os.listdir", "os.scandir", "os.listxattr", "os.getxattr")
_DEV_NULL = [os.path.realpath(os.devnull)]
_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC
# the path-changing os events: each written path's argument index, and its dir_fd's (None: takes none)
_OS_WRITES: Dict[str, Tuple[Tuple[int, Optional[int]], ...]] = {
    "os.mkdir": ((0, 2),), "os.rmdir": ((0, 1),), "os.remove": ((0, 1),),
    "os.rename": ((0, 2), (1, 3)), "os.link": ((0, 2), (1, 3)), "os.symlink": ((1, 2),),
    "os.chmod": ((0, 2),), "os.chown": ((0, 3),), "os.utime": ((0, 3),), "os.truncate": ((0, None),),
    "os.chflags": ((0, None),), "os.lchflags": ((0, None),), "os.setxattr": ((0, None),),
    "os.removexattr": ((0, None),),
    "shutil.rmtree": ((0, 1),), "shutil.move": ((0, None), (1, None)), "shutil.copytree": ((1, None),),
    "shutil.copyfile": ((1, None),),            # these four only name the target first; os.* events follow
}


def _fd_path(fd: int) -> Optional[str]:
    """The path an open descriptor names, or ``None`` for one that is no file (a pipe, a socket)."""
    try:
        if sys.platform == "darwin":
            import fcntl

            return os.fsdecode(fcntl.fcntl(fd, fcntl.F_GETPATH, bytes(1024)).rstrip(b"\0")) or None
        return os.readlink(f"/proc/self/fd/{fd}")
    except (OSError, ValueError):
        return None


def _resolve(path: Any, dir_fd: Any = None) -> Optional[str]:
    """The real path an audited argument names: a path (relative to ``dir_fd`` when one is given, else to
    the working directory) or a descriptor; ``None`` when it names no file."""
    if isinstance(path, int):
        return _fd_path(path)
    if not isinstance(path, (str, bytes, os.PathLike)):
        return None
    text = os.fsdecode(os.fspath(path))
    if isinstance(dir_fd, int) and dir_fd >= 0 and not os.path.isabs(text):
        base = _fd_path(dir_fd)
        if base is None:
            raise ConfinedWrite(f"{text} under descriptor {dir_fd}: a sandboxed function writes only in its "
                                "path folder")
        text = os.path.join(base, text)
    return os.path.realpath(text)


def _writable() -> List[str]:
    work = STATE.works[-1] if STATE.works else None
    return ([work] if work else []) + _DEV_NULL


def _check_write(p: Optional[str]) -> None:
    if p is not None and not _under(p, _writable()):
        raise ConfinedWrite(f"{p}: a sandboxed function writes only in its path folder")


def _audit(event: str, args: Any) -> None:
    if not STATE.guard:
        return
    if event in _PROCESS:
        raise ConfinedProcess(f"{event}: a sandboxed function creates no process; one that needs a tool runs "
                              "unsandboxed")
    if event in _NET_NAME or event in _NET_SEND:
        _network(event, args)
        return
    if event in _OS_WRITES:
        for i, d in _OS_WRITES[event]:
            _check_write(_resolve(args[i], args[d] if d is not None and d < len(args) else None))
        return
    if event == "sqlite3.connect":
        db = os.fsdecode(os.fspath(args[0])) if isinstance(args[0], (str, bytes, os.PathLike)) else ""
        query = ""
        if db.startswith("file:"):
            db, _, query = db[5:].partition("?")
            db = unquote(db)
        real = os.path.realpath(db)
        if db and db != ":memory:" and real != STATE.store and not (real in STATE.foreign and query == "mode=ro"):
            _check_write(real)
        return
    if event in _OS_READS:
        _check_read(_resolve(args[0] if args and args[0] is not None else "."), sys._getframe(1))
        return
    if event != "open":
        return
    path, mode, flags = (list(args) + [None, None, None])[:3]
    if not isinstance(path, (str, bytes, os.PathLike)):
        return                                      # a descriptor, opened (and checked) already
    p = os.path.realpath(os.fsdecode(os.fspath(path)))
    write = (isinstance(mode, str) and any(c in mode for c in "wax+")) or (
        isinstance(flags, int) and flags & _WRITE_FLAGS)
    if write:
        _check_write(p)
        return
    caller = sys._getframe(1)
    _check_read(p, caller)
    _note_open(p, caller)


def _note_open(p: str, caller: Any) -> None:
    """A mounted file the running body opened to read (a config, a yaml): part of its ``code`` item by its
    bytes, as a module it imports is, so an edit to it is a miss, never a stale hit. The import system's
    own reads of module files are its modules', counted already."""
    if not STATE.frames or caller.f_code.co_filename.startswith("<frozen importlib"):
        return
    m = next((m for m in STATE.mounts if _under(p, [os.path.realpath(m.path)])), None)
    if m is None or not os.path.isfile(p):
        return
    checkout = Path(os.path.realpath(m.checkout))
    with unguarded():                               # hashing it is the ledger's own read
        note_read(checkout, Path(p))


# -- base mode: an unsandboxed body's repo reads (Eval § 5.3) -----------------------------------------

class _BaseGuards(threading.local):
    def __init__(self) -> None:
        self.stack: List[Tuple[str, List[str]]] = []      # (repo root, allowed roots), innermost last


_BASE = _BaseGuards()
_BASE_HOOKED = False
_SOURCE_READERS = ("linecache", "tokenize", "traceback", "inspect")


@contextmanager
def base_confined(repo: Optional[Path], allowed: List[Any]) -> Iterator[None]:
    """While an unsandboxed body runs (in this thread): a file of its repo checkout ``repo`` opened to
    read, outside ``allowed`` (the dats, the art store, the ledger, the body's path folder) and the
    interpreter's folders, is ``UntracedRead`` (Eval § 5.3); the ``code/<repo>`` commit vouches for the
    code it imports, not for a config it opens. The import system and the ledger's own machinery read
    freely. ``repo`` ``None`` (no checkout): nothing is checked."""
    global _BASE_HOOKED
    if repo is None:
        yield
        return
    if not _BASE_HOOKED:
        sys.addaudithook(_base_audit)
        _BASE_HOOKED = True
    roots = [os.path.realpath(os.fspath(a)) for a in allowed if a] + _interpreter_roots()
    _BASE.stack.append((os.path.realpath(repo), roots))
    try:
        yield
    finally:
        _BASE.stack.pop()


def _base_audit(event: str, args: Any) -> None:
    if event != "open" or not _BASE.stack:
        return
    path, mode, flags = (list(args) + [None, None, None])[:3]
    if not isinstance(path, (str, bytes, os.PathLike)):
        return
    if isinstance(flags, int):
        if flags & os.O_ACCMODE == os.O_WRONLY:
            return                                  # a write: not a read of the repo
    elif isinstance(mode, str) and "r" not in mode and "+" not in mode:
        return
    repo, allowed = _BASE.stack[-1]
    p = os.path.realpath(os.fsdecode(os.fspath(path)))
    if not _under(p, [repo]) or _under(p, allowed):
        return
    f = sys._getframe(1)
    while f is not None:
        name = str(f.f_globals.get("__name__", ""))
        file = f.f_code.co_filename
        if file.startswith("<frozen importlib") or name in _SOURCE_READERS:
            return                                  # the import system, or source shown for a traceback
        if name == "dvc_dat" or name.startswith("dvc_dat."):
            return                                  # the ledger's own machinery
        if file.startswith("<") or not _under(os.path.realpath(file), _BASE.stack[-1][1]):
            break                                   # the body's own code (a library passes it on)
        f = f.f_back
    raise UntracedRead(f"{p}: an unsandboxed function reads a file of its repo outside the dats; mount the "
                       "function (its reads are then traced by their bytes) or read it through the ledger")


def _importing(frame: Any) -> Optional[str]:
    """The module whose import is running at ``frame`` (the innermost module body the import system
    called), or ``None`` outside any import."""
    f = frame
    while f is not None:
        if f.f_code.co_name == "<module>" and f.f_back is not None \
                and f.f_back.f_code.co_filename.startswith("<frozen importlib"):
            return str(f.f_globals.get("__name__", ""))
        f = f.f_back
    return None


def _check_read(p: Optional[str], caller: Any) -> None:
    """Reads: the mounts, the dats, the running body's path folder; the import system's own reads of
    module files; and, while a module from outside the mounts is being imported, the interpreter's
    folders (that module's data; the module itself is in ``fn``). Else ``UntracedRead``."""
    if p is None or _under(p, STATE.reads + _writable()):
        return
    if caller.f_code.co_filename.startswith("<frozen importlib") and _under(p, STATE.importable):
        return
    if _under(p, STATE.interpreter):
        mod = _importing(caller)
        if mod is not None and _mount_of(STATE.mounts, mod) is None:
            return
    raise UntracedRead(f"{p}: outside the mounts, the dats and the path folder")


_REAL_OS_OPEN: Any = None


def _os_open(path: Any, flags: int, mode: int = 0o777, *, dir_fd: Optional[int] = None) -> int:
    """``os.open`` in the worker: under the guard, a path relative to ``dir_fd`` is opened by the full path
    the descriptor names, so the ``open`` audit event (which carries no ``dir_fd``) checks the file the
    kernel would open, not the same name under the working directory."""
    if dir_fd is None or not STATE.guard or not isinstance(path, (str, bytes, os.PathLike)):
        return _REAL_OS_OPEN(path, flags, mode, dir_fd=dir_fd)
    text = os.fsdecode(os.fspath(path))
    if os.path.isabs(text):
        return _REAL_OS_OPEN(text, flags, mode)
    base = _fd_path(dir_fd)
    if base is None:
        raise ConfinedWrite(f"{text} under descriptor {dir_fd}: a sandboxed function opens a path only by "
                            "a descriptor naming a folder")
    return _REAL_OS_OPEN(os.path.join(base, text), flags, mode)


def install_worker(ledger: Any, mounts: List[Mount]) -> None:
    global IN_WORKER
    IN_WORKER = True
    if not any(isinstance(f, MountFinder) for f in sys.meta_path):
        from . import trace  # noqa: F401  (a body's first traced read imports it; under the guard an
        #                    editable install's source folder is unreadable to the import system)
        sys.meta_path.insert(0, MountFinder())
        sys.addaudithook(_audit)
        global _REAL_IMPORT, _REAL_IMPORT_MODULE
        import builtins

        _REAL_IMPORT, _REAL_IMPORT_MODULE = builtins.__import__, importlib.import_module
        builtins.__import__ = _tracking_import      # a body's imports, loaded already or not
        importlib.import_module = _tracking_import_module
        global _REAL_OS_OPEN
        _REAL_OS_OPEN, os.open = os.open, _os_open  # the ``open`` audit event carries no ``dir_fd``
        tempfile.gettempdir()                       # probed unconfined, so a default temp file in a body is
                                                    # refused by name (ConfinedWrite), not "no usable dir"
    STATE.mounts = mounts
    roots = [os.path.realpath(m.path) for m in mounts]
    STATE.reads = roots + [os.path.realpath(ledger._store.art.root)]
    STATE.interpreter = _interpreter_roots()
    STATE.importable = roots + [os.path.realpath(p) for p in sys.path if p and os.path.isdir(p)]
    store = getattr(ledger._store, "path", None)
    STATE.store = os.path.realpath(store) if isinstance(store, Path) else ""
    STATE.hosts, STATE.addrs = _ledger_endpoints(ledger.path)


def _cache_root() -> Optional[str]:
    """The caller's cache root (``backends.cache_root``), as a request ships it to the worker."""
    from .backends import cache_root

    root = cache_root()
    return None if root is None else str(root)


def read_only_ledger(target: Any, given: Any, base: Path) -> Any:
    """In the worker: a read-only handle on a ledger a body names, and what the hooks let it reach."""
    from .ledger import Ledger

    with unguarded():
        overlay = Path(tempfile.mkdtemp(prefix="foreign-", dir=os.environ.get("DAT_SCRATCH") or None))
        STATE.overlays.append(overlay)
        led = Ledger._opened(target, given, base, None, overlay)
        led.at()                                    # a ledger that does not open says so here, in the body's call
        hosts, addrs = _ledger_endpoints(led.path)
    STATE.hosts, STATE.addrs = STATE.hosts | hosts, STATE.addrs | addrs
    STATE.reads = STATE.reads + [os.path.realpath(led._store.art.root), os.path.realpath(overlay)]
    db = getattr(led._store, "path", None)
    if isinstance(db, Path):
        STATE.foreign = STATE.foreign | {os.path.realpath(db)}
    return led


def run_here(fn: Fn, plain: "Rev", kw: Dict[str, Any], enc: str, save: Any, name: Optional[str] = None,
             reduce: Optional[Tuple[str, str]] = None) -> Any:
    """In the worker: import the function from the mounts and run it, confined, then seal (``_close_run``).
    A ledger function gets the recording ``Rev``, its keys and, when it takes one, its ``path`` folder; a
    dat's run function (``fn.kind == "dat"``) gets the dat made from its keys, the spec, in the work
    folder, run by the dat world's ``_execute``."""
    from .trace import RunFrame, running

    outer_guard = STATE.guard
    STATE.guard = False                             # around the body, the ledger's own machinery runs
    try:
        env = current_env()
        mounts, rows = mounts_for(plain, env)
        STATE.mounts = mounts
        modname, attr_name = fn._info["modname"], fn._info["attr"]
        work = Path(tempfile.mkdtemp(prefix="work-", dir=os.environ.get("DAT_SCRATCH") or None)) \
            if fn._takes_path else None
        rec: Dict[str, str] = {}
        reading = RunFrame(plain, rec, enc)
        with _body(work, fn._info["prefix"]) as frame, running(reading):
            cwd = os.getcwd()
            try:
                if work is not None and fn.kind != "dat":
                    os.chdir(work)                  # a relative path resolves in the dat being produced
                if reduce is not None:              # accs and more loaded and recorded
                    kw = reduce_args(reading.rev, kw)
                STATE.guard = True                  # the module's own load is confined like the body
                try:
                    obj = getattr(importlib.import_module(modname), attr_name)
                    if fn.kind == "dat":
                        if not callable(obj) or fn_mark(obj) is not None:
                            raise TypeError(f"{fn.name} is {obj!r}, not a dat's run function")
                    elif fn_mark(obj) is None:
                        raise TypeError(f"{fn.name!r} is not a ledger function (mark it @dat.fn)")
                    else:
                        args = dict(kw, path=work) if work is not None else kw
                        out = obj(reading.rev, **args)
                finally:
                    STATE.guard = False
                    os.chdir(cwd)
                if fn.kind == "dat":
                    out = hooks.layer()["run_dat"](fn, obj, kw, work)
            except BaseException:
                drop_work(work, None)
                raise
        if fn.kind == "dat":
            alias_reads(plain, out, rec)
            value = _close_run(fn, plain, rec, frame, mounts, rows, env, enc, save, name, out, work, reduce)
            if work is not None and not work.exists():  # its folder is gone: so is the dat world's index of it
                hooks.manager()._index_forget(str(work / "dat"))
            return value
        value = wrap_result(fn.name, obj, out)
        return _close_run(fn, plain, rec, frame, mounts, rows, env, enc, save, name, value, work, reduce)
    finally:
        STATE.guard = outer_guard




@contextmanager
def _body(work: Optional[Path], mount: Optional[str] = None) -> Iterator[_Frame]:
    """One running body: its frame (the modules it loads, ``frame.loaded`` once done) and its path folder,
    the one place it writes."""
    frame = _Frame(mount)
    STATE.frames.append(frame)
    STATE.works.append(os.path.realpath(work) if work is not None else None)
    try:
        yield frame
    finally:
        STATE.frames.pop()
        STATE.works.pop()
        new = set(sys.modules) - frame.before
        base = STATE.frames[0].before if STATE.frames else frame.before     # what the server held: infrastructure
        frame.loaded = (new - frame.claimed) | _pulled(frame.requested, base)
        if STATE.frames:
            STATE.frames[-1].claimed |= new         # a nested body's loads are its own entry's


def _close_run(fn: Fn, plain: "Rev", rec: Dict[str, str], frame: _Frame, mounts: List[Mount],
               rows: Dict[str, Dict[str, str]], env: Env, enc: str, save: Any, name: Optional[str],
               value: Any, work: Optional[Path], reduce: Optional[Tuple[str, str]] = None) -> Any:
    """A run's code (the modules it loaded and the mounted files it read, beside ``fn``'s), its trace, and
    the result: a draft carrying its ``RunTrace`` (``save`` False) or the memo entry, provenance
    ``eval:sandbox``."""
    loaded = frame.loaded
    mounted = sorted(n for n in loaded if _mount_of(mounts, n) is not None)
    mods = module_shas(closure(mounts, [fn._info["modname"], *mounted]))
    mods = dict(sorted({**mods, **frame.read, **third_party_items(loaded)}.items()))
    ran = fn.code._with_modules(mods)
    trace = dict(rec)
    trace.update({"code": ran.subject, "fn": fn.name, **platform_items(env)})
    salt = rows.get(fn._info["prefix"], {}).get("salt")
    if salt is not None:
        trace["salt"] = salt
    if save is False:
        attach_run(value, run_trace(fn, plain, trace, enc, "eval:sandbox", ran, reduce=reduce))
        drop_work(work, value)
        return value
    sealed = seal_entry(fn, plain, value, trace, enc, "eval:sandbox", ran, into=save, name=name, reduce=reduce)
    drop_work(work, sealed)
    return sealed


# -- the parent's view of a worker ---------------------------------------------------------------------

def send(stream: Any, obj: Any) -> None:
    data = pickle.dumps(obj, protocol=4)
    stream.write(struct.pack(">Q", len(data)) + data)
    stream.flush()


def recv(stream: Any) -> Any:
    head = stream.read(8)
    if len(head) < 8:
        raise EOFError("the worker closed its channel")
    (n,) = struct.unpack(">Q", head)
    return pickle.loads(stream.read(n))


def encode_key(v: Any, plain: "Rev") -> Any:
    """A key across the pipe: a ``Ref`` or a sealed ``Value`` by its subject; on another ledger by the name it was
    given, with that ledger's location and the revision, so that a read through it is recorded under that name
    ."""
    from .fn import ledger_key
    from .rev import Ref
    from .value import Value

    if not isinstance(v, (Ref, Value)):
        return v
    rev = v.rev
    if rev is None or ledger_key(rev.ledger) == ledger_key(plain.ledger):
        return ("__ref__", v.subject)
    return ("__ref__", v._given if isinstance(v, Ref) else v.subject, str(rev.ledger.path), rev.id)


#: Seconds a warm server may sit idle before it is retired (stopped; the next call starts a fresh one).
IDLE_SECONDS = 600.0


class Server:
    """One warm ``python -I`` process per environment (the interpreter): it forks a fresh child per call,
    and is retired once idle for ``IDLE_SECONDS``."""

    def __init__(self) -> None:
        self.scratch = Path(tempfile.mkdtemp(prefix="ledger-worker-"))
        env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "TMPDIR", "LANG", "CUDA_VISIBLE_DEVICES")}
        env["DAT_SCRATCH"] = str(self.scratch)
        self.proc = subprocess.Popen([sys.executable, "-I", "-m", "dvc_dat.ledger.worker"], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, cwd=str(self.scratch), env=env)
        self.lock = threading.Lock()
        self.retired = False
        self.last = time.monotonic()
        self.timer: Optional[threading.Timer] = None
        self._arm()

    def alive(self) -> bool:
        return self.proc.poll() is None

    def _arm(self) -> None:
        """(Re)start the idle clock: ``IDLE_SECONDS`` from now with no call, the server is retired."""
        if self.timer is not None:
            self.timer.cancel()
        self.timer = threading.Timer(IDLE_SECONDS, self._idle)
        self.timer.daemon = True
        self.timer.start()

    def _idle(self) -> None:
        """The idle clock ran out: retire the server unless a call holds it (then the call re-arms it)."""
        with _SERVERS_LOCK:
            if not self.lock.acquire(blocking=False):
                return
            try:
                if time.monotonic() - self.last < IDLE_SECONDS:
                    return                          # used since this clock started: a newer one runs
                self.retired = True
                if _SERVERS.get(self.key) is self:
                    del _SERVERS[self.key]
            finally:
                self.lock.release()
        self.close()

    @property
    def key(self) -> str:
        return sys.executable

    def _ask(self, req: Dict[str, Any]) -> Dict[str, Any]:
        broken = False
        with self.lock:
            retired = self.retired
            if not retired:
                try:
                    send(self.proc.stdin, req)
                    resp = recv(self.proc.stdout)
                except BaseException:
                    # interrupted between send and recv (a `lock=` alarm, ^C): the reply may still come,
                    # and the next call would read it as its own; the server goes, the next starts afresh
                    self.retired = broken = True
                    raise
                finally:
                    if broken:
                        self._drop()
                self.last = time.monotonic()
                self._arm()
        if retired:                                 # retired between being handed out and this call
            return _server()._ask(req)
        if not resp["ok"]:
            _raise(resp)
        return resp

    def _drop(self) -> None:
        """Kill the server and forget it (its pipe is out of step)."""
        if self.timer is not None:
            self.timer.cancel()
        self.proc.kill()
        with _SERVERS_LOCK:
            if _SERVERS.get(self.key) is self:
                del _SERVERS[self.key]

    def call(self, fn: Fn, plain: "Rev", kw: Dict[str, Any], seal: bool, env: Env,
             reduce: Optional[Dict[str, Any]] = None) -> Any:
        """One call in a forked child. A dat's run function also ships its template, its
        class and the caller's dat world (its folders, built afresh there as a ``DatManager``). A reduce step
        ships ``reduce``, its ``db/keys`` and rows, and ``accs`` and ``more`` as lists, each by its subject."""
        keys = {k: encode_key(v, plain) for k, v in kw.items()}
        if reduce is not None:
            for p in REDUCE_PARAMS:
                keys[p] = [encode_key(v, plain) for v in kw[p]]
        req = {"op": "call", "ledger": str(plain.ledger.path), "rev": plain.id, "name": fn.name,
               "keys": keys, "seal": seal, "env": _ship_env(env), "reduce": reduce,
               "ledgers": shipped_section(), "read_guard": shipped_read_guard(),
               "body_guards": shipped_body_guards(), "cache": _cache_root()}
        if fn.kind == "dat":
            req.update({"template": fn._template, "returns": fn._returns, "world": hooks.layer()["world_of"]()})
        return _result(plain, self._ask(req), seal)

    def version(self, plain: "Rev", prefix: str, env: Env) -> Optional[str]:
        """The mounted root ``prefix``'s ``__version__``, imported in a forked child (``import_version``)."""
        resp = self._ask({"op": "version", "ledger": str(plain.ledger.path), "rev": plain.id, "prefix": prefix,
                          "env": _ship_env(env), "cache": _cache_root()})
        return resp["version"]

    def close(self) -> None:
        if self.timer is not None:
            self.timer.cancel()
        if self.alive():
            try:
                self.proc.stdin.close()
                self.proc.wait(timeout=5)
            except Exception:
                self.proc.kill()


def _result(plain: "Rev", resp: Dict[str, Any], seal: bool) -> Any:
    """A child's reply as the call's value: the sealed entry loaded, or the draft unpickled with its preds;
    what the run warned is warned here."""
    from .rev import Ref

    for category, message in resp.get("warnings", ()):
        warnings.warn(message, category, stacklevel=4)
    if seal:
        return Ref(plain.ledger.at(), resp["subject"])._load()
    v = pickle.loads(resp["value"])
    top = plain.ledger.at()
    v.__dict__["_preds"] = {k: _unship(top, x) for k, x in resp.get("preds", {}).items()}
    return v


def _ship_env(env: Env) -> Dict[str, Any]:
    return {r: (c.version, c.commit, c.dirty, str(c.path) if c.path else None) for r, c in env.code.items()}


def _raise(resp: Dict[str, Any]) -> None:
    """Raise a failed reply's exception, the child's traceback on it."""
    exc = None
    if resp.get("exc") is not None:
        try:
            exc = pickle.loads(resp["exc"])
        except Exception:
            exc = None
    if not isinstance(exc, BaseException):
        exc = RuntimeError(f"{resp['type']}: {resp['message']}")
    try:
        exc.worker_traceback = resp["traceback"]  # type: ignore[attr-defined]
    except Exception:
        pass
    raise exc


_SERVERS: Dict[str, Server] = {}
_SERVERS_LOCK = threading.Lock()


def _server() -> Server:
    """The warm server of this environment (``sys.executable``), started on first use."""
    with _SERVERS_LOCK:
        s = _SERVERS.get(sys.executable)
        if s is None or not s.alive():
            s = _SERVERS[sys.executable] = Server()
        return s


def shutdown() -> None:
    """Stop every server (also run at exit)."""
    with _SERVERS_LOCK:
        for s in _SERVERS.values():
            s.close()
        _SERVERS.clear()


atexit.register(shutdown)


def _warm() -> None:
    """What every child shares, loaded once before any fork: the ledger's machinery and the Dat layer (never a
    mounted module, never CUDA), the installed distributions' map and the platform record (probed
    once here, so no child runs ``nvidia-smi``)."""
    from . import kept, ledger, namespace, rev, rundat, store, trace, txn, value  # noqa: F401
    from .. import do, just  # noqa: F401 - `@command` on a mounted function imports just in the body
    from .env import platform_record

    hooks.layer()                       # the Dat layer: a body's `Dat`, a dat run's world
    _dist_map()
    platform_record()


def worker_main() -> None:
    """The server's loop: one request, one forked child, one reply, until its stdin closes."""
    proto_in = sys.stdin.buffer
    proto_out = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)
    _warm()
    while True:
        try:
            req = recv(proto_in)
        except EOFError:
            return
        send(proto_out, _fork_call(req))


def _fork_call(req: Dict[str, Any]) -> Dict[str, Any]:
    """One request in a child forked from this warm server, its reply. A child's nested call under another
    mount comes back up its channel (``{"nested": request}``) and runs in a child of its own, forked
    from here as fresh as the first; its reply goes back down."""
    r, w = os.pipe()                                # child -> server: nested requests, then the reply
    r2, w2 = os.pipe()                              # server -> child: nested replies
    pid = os.fork()
    if pid == 0:                                    # the child: one call, then gone
        global _UPSTREAM
        os.close(r)
        os.close(w2)
        status = 0
        try:
            with os.fdopen(w, "wb") as out, os.fdopen(r2, "rb") as back:
                _UPSTREAM = _Upstream(out, back)
                serve(req, out)
        except BaseException:  # noqa: BLE001 - the parent reports a child that never replied
            status = 1
        finally:
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(status)
    os.close(w)
    os.close(r2)
    resp = None
    with os.fdopen(r, "rb") as inp, os.fdopen(w2, "wb") as down:
        while True:
            try:
                msg = recv(inp)
            except (EOFError, pickle.UnpicklingError, struct.error):
                break
            if isinstance(msg, dict) and "nested" in msg:
                send(down, _fork_call(msg["nested"]))
                continue
            resp = msg
            break
    _pid, status = os.waitpid(pid, 0)
    if resp is None:
        resp = {"ok": False, "exc": None, "type": "WorkerDied",
                "message": f"the sandboxed call's process ended (exit code "
                           f"{os.waitstatus_to_exitcode(status)}) before it replied",
                "traceback": ""}
    return resp


class _Upstream:
    """In a child: the channel to the server it was forked from, which runs a nested call under another
    mount in a fresh child of its own (``Server``'s ``call`` and ``version``, over the child's pipes)."""

    def __init__(self, out: Any, back: Any) -> None:
        self.out, self.back = out, back

    def _ask(self, req: Dict[str, Any]) -> Dict[str, Any]:
        send(self.out, {"nested": req})
        resp = recv(self.back)
        if not resp["ok"]:
            _raise(resp)
        return resp

    call = Server.call
    version = Server.version


_UPSTREAM: Optional[_Upstream] = None


def serve(req: Dict[str, Any], out: Any) -> None:
    """In the forked child: confine this process, run the call, reply on ``out``."""
    from .env import Checkout, platform_record, platform_tag, set_env_provider
    from .ledger import Ledger
    from .named import adopt_body_guards, adopt_read_guard, adopt_section, handle_at
    from .rev import Ref

    try:
        code = {r: Checkout(v, c, d, Path(p) if p else None) for r, (v, c, d, p) in req["env"].items()}
        env = Env(code, platform_tag(), record=platform_record())     # where the function runs
        set_env_provider(lambda env=env: env)
        if req.get("cache"):                        # the caller's cache root, whatever named it there
            os.environ[CACHE_ENV] = req["cache"]
        ledger = Ledger(req["ledger"])
        plain = ledger.at(req["rev"])
        mounts, _rows = mounts_for(plain, env)
        install_worker(ledger, mounts)
        if req["op"] == "version":
            send(out, {"ok": True, "version": import_version(req["prefix"])})
            return
        if req.get("world") is not None:            # a dat's run function: the caller's dat world
            w = req["world"]
            hooks.layer()["install_world"](w, plain)
            STATE.reads = STATE.reads + [os.path.realpath(f) for f in w["dat_folders"]] + (
                [os.path.realpath(w["art_folder"])] if w["art_folder"] else [])
        adopt_section(req["ledgers"], read_only_ledger)
        adopt_read_guard(req["read_guard"])
        adopt_body_guards(req.get("body_guards"))

        def key(v: Any) -> Any:
            if not (isinstance(v, tuple) and v and v[0] == "__ref__"):
                return v
            return Ref(ledger.at() if len(v) == 2 else handle_at(v[2]).at(v[3]), v[1])
        keys = {k: key(v) for k, v in req["keys"].items()}
        step = req.get("reduce")
        if step is not None:                        # accs and more: lists, each ref unshipped
            for p in REDUCE_PARAMS:
                keys[p] = [key(v) for v in keys[p]]
        fn = plain.ns.load(req["name"])
        if not isinstance(fn, Fn):
            raise TypeError(f"{req['name']!r} resolves to {fn!r} in the worker, not a function")
        if fn.kind == "dat":
            fn = dataclasses.replace(fn, _template=req.get("template"), _returns=req.get("returns") or "")
        kw = fn._bind(keys)
        with warnings.catch_warnings(record=True) as caught:  # the caller's, not the worker's stderr
            if step is None:
                value = run_here(fn, plain, kw, _enc(kw), req["seal"])
            else:
                value = run_here(fn, plain, kw, step["enc"], req["seal"], reduce=tuple(step["rows"]))
        said = [(_warning_class(w.category), str(w.message)) for w in caught]
        if req["seal"]:
            send(out, {"ok": True, "subject": value.subject, "warnings": said})
        else:
            preds = {k: _ship(v) for k, v in value.__dict__.pop("_preds", {}).items()}
            send(out, {"ok": True, "value": pickle.dumps(value), "preds": preds, "warnings": said})
    except BaseException as e:  # noqa: BLE001 - every failure goes back to the parent
        try:
            blob = pickle.dumps(e)
        except Exception:
            blob = None
        send(out, {"ok": False, "exc": blob, "type": type(e).__name__, "message": str(e),
                   "traceback": traceback.format_exc()})
    finally:
        for overlay in STATE.overlays:
            shutil.rmtree(overlay, ignore_errors=True)


def _warning_class(category: Any) -> Any:
    """A warning's class as it crosses the pipe: a built-in one as itself, any other as ``UserWarning``
    (a mounted module's class would not unpickle in the caller)."""
    return category if getattr(category, "__module__", None) == "builtins" else UserWarning


def _ship(v: Any) -> Any:
    """A pred across the pipe: a sealed ``Value`` or a ``Ref`` by its subject (a Ref does not pickle)."""
    from .rev import Ref
    from .value import Value

    if isinstance(v, (list, tuple)):
        return [_ship(x) for x in v]
    if isinstance(v, Ref) or (isinstance(v, Value) and v.subject is not None):
        return ("__ref__", v.subject)
    return v


def _unship(top: "Rev", v: Any) -> Any:
    from .rev import Ref

    if isinstance(v, tuple) and len(v) == 2 and v[0] == "__ref__":
        return Ref(top, v[1])
    if isinstance(v, list):
        return [_unship(top, x) for x in v]
    return v


def _enc(keys: Dict[str, Any]) -> str:
    from .codec import canonical
    from .fn import encode_keys

    return canonical(encode_keys(keys))

