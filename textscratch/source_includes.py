"""Collect whole scratchblocks files once per target, in discovery order."""

from dataclasses import dataclass
from pathlib import Path
import re

from .string_utils import strip_line_comment


class IncludeError(ValueError):
    """An include cannot be resolved within the project's scripts folder."""


@dataclass
class SourceBundle:
    content: str
    # Flattened line number -> (project-relative filename, original line number).
    locations: dict[int, tuple[str, int]]


def load_source(code_path: str, project_root: str | None = None) -> SourceBundle:
    """Append each discovered file's non-directive text, entry file first.

    Includes always name a file relative to project_root/scripts, with an
    optional .scratchblocks suffix. Unreferenced files are never loaded.
    A fresh traversal for every call keeps included code local to its target.
    """
    entry = Path(code_path).resolve()
    project = Path(project_root).resolve() if project_root is not None else None
    scripts = (project / "scripts").resolve() if project is not None else None
    lines: list[str] = []
    locations: dict[int, tuple[str, int]] = {}
    seen: set[Path] = set()
    pending = [(entry, None)]

    def display(path: Path) -> str:
        return path.relative_to(project).as_posix() if project and path.is_relative_to(project) else str(path)

    def resolve_include(name: str, origin: str) -> Path:
        if project is None or scripts is None:
            raise IncludeError(f"{origin}: #include requires project_root")
        name = name.replace("\\", "/")
        parts = name.split("/")
        if (not name or name.startswith("/") or any(p in ("", "..") for p in parts)
                or any(c in name for c in ':*?"<>|\x00')):
            raise IncludeError(f"{origin}: invalid #include path {name!r}; use a path inside scripts/")
        if not name.endswith(".scratchblocks"):
            name += ".scratchblocks"
        try:
            target = (scripts / name).resolve()
            if not scripts.is_relative_to(project) or not target.is_relative_to(scripts):
                raise IncludeError(f"{origin}: #include path escapes scripts/: {name!r}")
            if not target.is_file():
                raise IncludeError(f"{origin}: included file not found: scripts/{name}")
        except (OSError, RuntimeError) as exc:
            raise IncludeError(f"{origin}: cannot resolve #include {name!r}: {exc}") from exc
        return target

    # Iterative depth-first traversal also handles very deep chains and cycles.
    while pending:
        path, origin = pending.pop()
        if path in seen:
            continue
        seen.add(path)
        try:
            content = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise IncludeError(f"{origin or display(path)}: cannot read {display(path)}: {exc}") from exc
        children = []
        for number, line in enumerate(content.splitlines(), start=1):
            directive = strip_line_comment(line.strip())
            match = re.fullmatch(r"#include(?:\s+(.*))?", directive)
            if match:
                location = f"{display(path)}:{number}"
                children.append((resolve_include((match[1] or "").strip(), location), location))
                line = ""
            lines.append(line)
            locations[len(lines)] = (display(path), number)
        # A missing trailing newline must never join two blocks across files.
        lines.append("")
        pending.extend(reversed(children))
    return SourceBundle("\n".join(lines), locations)
