"""Model libraries: the primary library and any number of extra libraries (ADR 0183).

The primary library is the directory `LM_MODELS_PATH` names (default `<project root>/models`). An extra library is
another directory of model files, mounted under a name: the path `<name>/a/b` of the primary library's namespace
names the file `a/b` of that extra library. The GUI lists an extra library as a top-level folder of the model tree,
the loader finds its models by such paths, and a rooted import written in a file of an extra library is looked up
first in that library and then in the primary library. A file of the primary library never resolves into an extra
library, so the primary library stays complete without them.

`LM_MODELS_EXTRA` lists the extra libraries as `name=path` entries separated by `;`; a relative path is taken from
the project root, and an entry without `name=` is mounted under the name of its folder. A name is letters, digits,
`_` and `-`, and no top-level folder of the primary library may carry it.

This module holds pure functions over (primary root, extra libraries) so that a LoaderEngine built in a test, with
no environment, sees no extra library.
"""

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Tuple

_NAME = re.compile(r'^[A-Za-z0-9_-]+$')


@dataclass(frozen=True)
class ExtraLibrary:
    name: str
    root: str


def parse_extra_libraries(raw: Optional[str], base: Path) -> Tuple[ExtraLibrary, ...]:
    """Reads the value of LM_MODELS_EXTRA. Raises ValueError on a malformed entry or a repeated name."""
    libraries: List[ExtraLibrary] = []
    for entry in (raw or '').split(';'):
        entry = entry.strip()
        if not entry:
            continue
        name, sep, path = entry.partition('=')
        if not sep:
            name, path = '', entry
        path = path.strip()
        root = Path(path) if os.path.isabs(path) else base / path
        name = name.strip() or root.name
        if not _NAME.match(name):
            raise ValueError(f"LM_MODELS_EXTRA: library name {name!r} must be letters, digits, _ or -")
        if any(lib.name == name for lib in libraries):
            raise ValueError(f"LM_MODELS_EXTRA: library name {name!r} is given twice")
        libraries.append(ExtraLibrary(name, str(root)))
    return tuple(libraries)


def check_mounts(primary: str, extras: Sequence[ExtraLibrary]) -> None:
    """A mount name must not shadow a top-level folder of the primary library, and every extra root must exist."""
    for lib in extras:
        if not os.path.isdir(lib.root):
            raise ValueError(f"Extra model library {lib.name!r}: {lib.root} is not a directory")
        if os.path.exists(os.path.join(primary, lib.name)):
            raise ValueError(f"Extra model library {lib.name!r}: the primary library already has a folder {lib.name}")


def _norm(key: str) -> str:
    return key.replace('\\', '/').lstrip('/')


def split_key(key: str, extras: Sequence[ExtraLibrary]) -> Tuple[Optional[ExtraLibrary], str]:
    """Splits a library path into (the extra library it names, the path inside it); (None, key) for the primary."""
    key = _norm(key)
    head, _, rest = key.partition('/')
    for lib in extras:
        if head == lib.name:
            return lib, rest
    return None, key


def _inside(path: str, root: str) -> bool:
    path_real, root_real = os.path.realpath(path), os.path.realpath(root)
    return path_real == root_real or path_real.startswith(root_real + os.sep)


def resolve_key(key: str, primary: str, extras: Sequence[ExtraLibrary]) -> str:
    """The file a library path names. Raises ValueError when the path leaves the library it names."""
    lib, rest = split_key(key, extras)
    root = lib.root if lib else primary
    target = os.path.join(root, rest.replace('/', os.sep)) if rest else root
    if not _inside(target, root):
        raise ValueError(f"Path outside the model library: {key}")
    return target


def owning_root(path: str, primary: str, extras: Sequence[ExtraLibrary]) -> Optional[str]:
    """The root of the library holding a file, or None for a file outside every library."""
    for lib in extras:
        if _inside(path, lib.root):
            return lib.root
    if primary and _inside(path, primary):
        return primary
    return None


def key_of(path: str, primary: str, extras: Sequence[ExtraLibrary]) -> Optional[str]:
    """The library path of a file, or None for a file outside every library."""
    for lib in extras:
        if _inside(path, lib.root):
            rel = os.path.relpath(os.path.realpath(path), os.path.realpath(lib.root)).replace(os.sep, '/')
            return lib.name if rel == '.' else f"{lib.name}/{rel}"
    if primary and _inside(path, primary):
        rel = os.path.relpath(os.path.realpath(path), os.path.realpath(primary)).replace(os.sep, '/')
        return '' if rel == '.' else rel
    return None


def import_roots(path: str, primary: str, extras: Sequence[ExtraLibrary]) -> List[str]:
    """The roots a rooted import in this file is looked up in, in order: its own library, then the primary one."""
    own = owning_root(path, primary, extras)
    if own is None:
        return []
    roots = [own]
    if primary and os.path.realpath(own) != os.path.realpath(primary):
        roots.append(primary)
    return roots


def all_roots(primary: str, extras: Iterable[ExtraLibrary]) -> List[Tuple[str, str]]:
    """(mount prefix, root) for every library, the primary first with the prefix ''."""
    return [('', primary)] + [(lib.name, lib.root) for lib in extras]
