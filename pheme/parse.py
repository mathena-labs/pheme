"""Read dependency files and plain name lists. No registry calls."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

from packaging.requirements import InvalidRequirement, Requirement

from pheme.models import Diagnostic

_SKIP_OPTIONS = {
    "--hash",
    "--index-url",
    "-i",
    "--extra-index-url",
    "--find-links",
    "-f",
    "--no-binary",
    "--only-binary",
    "--prefer-binary",
    "--require-hashes",
    "--use-feature",
    "--trusted-host",
    "--no-index",
}


@dataclass(frozen=True)
class Declared:
    name: str
    ecosystem: str
    path: str | None = None
    line: int | None = None


def discover(directory: Path) -> tuple[list[Path], list[Diagnostic]]:
    """Dependency files in one directory. Not recursive.

    When package.json and package-lock.json are both present, the lockfile
    wins so each npm name is checked once.
    """
    diagnostics: list[Diagnostic] = []
    found: list[Path] = []
    requirements = sorted(path for path in directory.glob("requirements*.txt") if path.is_file())
    found.extend(requirements)
    pyproject = directory / "pyproject.toml"
    if pyproject.is_file():
        found.append(pyproject)
    package_json = directory / "package.json"
    package_lock = directory / "package-lock.json"
    if package_lock.is_file():
        found.append(package_lock)
        if package_json.is_file():
            diagnostics.append(
                Diagnostic(
                    path=str(package_json),
                    message="skipped because package-lock.json is present",
                )
            )
    elif package_json.is_file():
        found.append(package_json)
    return found, diagnostics


def parse_paths(
    paths: list[Path],
    *,
    default_ecosystem: str,
    include_dev: bool,
) -> tuple[list[Declared], list[Diagnostic]]:
    declared: list[Declared] = []
    diagnostics: list[Diagnostic] = []
    seen_files: set[Path] = set()
    for path in paths:
        if path.is_dir():
            files, notes = discover(path)
            diagnostics.extend(notes)
            if not files:
                diagnostics.append(
                    Diagnostic(path=str(path), message="no dependency files in this directory")
                )
            for item in files:
                _consume(item, declared, diagnostics, seen_files, default_ecosystem, include_dev)
        else:
            _consume(path, declared, diagnostics, seen_files, default_ecosystem, include_dev)
    return _dedupe(declared), diagnostics


def parse_names_file(path: Path, *, default_ecosystem: str) -> tuple[list[Declared], list[Diagnostic]]:
    text = path.read_text(encoding="utf-8")
    declared, diagnostics = _names_from_text(text, str(path), default_ecosystem)
    return _dedupe(declared), diagnostics


def parse_name_args(names: list[str], *, default_ecosystem: str) -> tuple[list[Declared], list[Diagnostic]]:
    declared: list[Declared] = []
    diagnostics: list[Diagnostic] = []
    for raw in names:
        item, note = _one_name(raw, default_ecosystem, path=None, line=None)
        if note:
            diagnostics.append(Diagnostic(path="<names>", message=note))
        declared.extend(item)
    return _dedupe(declared), diagnostics


def _consume(
    path: Path,
    declared: list[Declared],
    diagnostics: list[Diagnostic],
    seen: set[Path],
    default_ecosystem: str,
    include_dev: bool,
) -> None:
    resolved = path.resolve()
    if resolved in seen:
        return
    seen.add(resolved)
    if not path.is_file():
        diagnostics.append(Diagnostic(path=str(path), message="file not found"))
        return
    name = path.name
    try:
        if name == "pyproject.toml":
            found, notes = _parse_pyproject(path, include_dev)
        elif name == "package.json":
            found, notes = _parse_package_json(path, include_dev)
        elif name == "package-lock.json":
            found, notes = _parse_package_lock(path)
        elif name.startswith("requirements") and name.endswith(".txt"):
            found, notes = _parse_requirements(path, seen, include_dev)
        elif name.endswith(".txt"):
            found, notes = parse_names_file(path, default_ecosystem=default_ecosystem)
        else:
            diagnostics.append(
                Diagnostic(
                    path=str(path),
                    message="unsupported file; expected requirements, pyproject, or package.json",
                )
            )
            return
    except (OSError, UnicodeError, tomllib.TOMLDecodeError, ValueError) as exc:
        diagnostics.append(Diagnostic(path=str(path), message=f"could not read file: {exc}"))
        return
    declared.extend(found)
    diagnostics.extend(notes)


def _parse_requirements(
    path: Path,
    seen: set[Path],
    include_dev: bool,
) -> tuple[list[Declared], list[Diagnostic]]:
    del include_dev  # requirements files have no separate dev table
    declared: list[Declared] = []
    diagnostics: list[Diagnostic] = []
    text = path.read_text(encoding="utf-8")
    for line_number, raw in enumerate(text.splitlines(), start=1):
        stripped = raw.split("#", 1)[0].strip()
        if not stripped:
            continue
        if stripped.startswith(("-r ", "--requirement ")):
            included = stripped.split(None, 1)[1]
            nested = (path.parent / included).resolve()
            if nested in seen:
                continue
            if not nested.is_file():
                diagnostics.append(
                    Diagnostic(path=str(path), message=f"line {line_number}: included file not found")
                )
                continue
            seen.add(nested)
            nested_declared, nested_notes = _parse_requirements(Path(nested), seen, True)
            declared.extend(nested_declared)
            diagnostics.extend(nested_notes)
            continue
        if stripped.startswith(("-c ", "--constraint ")):
            diagnostics.append(
                Diagnostic(path=str(path), message=f"line {line_number}: constraints file is not scanned")
            )
            continue
        if stripped.startswith(("-e ", "--editable ")):
            diagnostics.append(
                Diagnostic(path=str(path), message=f"line {line_number}: editable requirement skipped")
            )
            continue
        option = stripped.split()[0]
        if option in _SKIP_OPTIONS or (stripped.startswith("-") and not stripped.startswith("-e")):
            continue
        try:
            requirement = Requirement(stripped)
        except InvalidRequirement:
            diagnostics.append(
                Diagnostic(path=str(path), message=f"line {line_number}: could not parse requirement")
            )
            continue
        if requirement.url:
            diagnostics.append(
                Diagnostic(path=str(path), message=f"line {line_number}: URL requirement skipped")
            )
            continue
        declared.append(
            Declared(name=requirement.name, ecosystem="pypi", path=str(path), line=line_number)
        )
    return declared, diagnostics


def _parse_pyproject(path: Path, include_dev: bool) -> tuple[list[Declared], list[Diagnostic]]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    text = path.read_text(encoding="utf-8")
    declared: list[Declared] = []
    project = data.get("project") or {}
    for spec in project.get("dependencies") or []:
        _add_requirement_spec(declared, spec, path, text)
    if include_dev:
        optional = project.get("optional-dependencies") or {}
        for specs in optional.values():
            for spec in specs or []:
                _add_requirement_spec(declared, spec, path, text)
    tool = data.get("tool") or {}
    poetry = tool.get("poetry") or {}
    _add_poetry_table(declared, poetry.get("dependencies") or {}, path, text)
    if include_dev:
        _add_poetry_table(declared, poetry.get("dev-dependencies") or {}, path, text)
        groups = poetry.get("group") or {}
        for group in groups.values():
            if isinstance(group, dict):
                _add_poetry_table(declared, group.get("dependencies") or {}, path, text)
        for specs in (data.get("dependency-groups") or {}).values():
            for spec in specs or []:
                if isinstance(spec, str):
                    _add_requirement_spec(declared, spec, path, text)
    return declared, []


def _add_requirement_spec(declared: list[Declared], spec: object, path: Path, text: str) -> None:
    if not isinstance(spec, str):
        return
    try:
        requirement = Requirement(spec)
    except InvalidRequirement:
        return
    if requirement.url:
        return
    declared.append(
        Declared(
            name=requirement.name,
            ecosystem="pypi",
            path=str(path),
            line=_find_line(text, requirement.name),
        )
    )


def _add_poetry_table(declared: list[Declared], table: object, path: Path, text: str) -> None:
    if not isinstance(table, dict):
        return
    for name, value in table.items():
        if name.lower() == "python":
            continue
        if isinstance(value, dict) and ("path" in value or "git" in value or "url" in value):
            continue
        declared.append(
            Declared(name=str(name), ecosystem="pypi", path=str(path), line=_find_line(text, str(name)))
        )


def _parse_package_json(path: Path, include_dev: bool) -> tuple[list[Declared], list[Diagnostic]]:
    import json

    data = json.loads(path.read_text(encoding="utf-8"))
    text = path.read_text(encoding="utf-8")
    if not isinstance(data, dict):
        return [], [Diagnostic(path=str(path), message="package.json must be an object")]
    declared: list[Declared] = []
    sections = ["dependencies", "optionalDependencies", "peerDependencies"]
    if include_dev:
        sections.append("devDependencies")
    for section in sections:
        table = data.get(section) or {}
        if not isinstance(table, dict):
            continue
        for name, spec in table.items():
            if not isinstance(name, str) or not isinstance(spec, str):
                continue
            if spec.startswith(("file:", "link:", "workspace:", "git:", "git+", "http:", "https:")):
                continue
            declared.append(
                Declared(name=name, ecosystem="npm", path=str(path), line=_find_line(text, name))
            )
    return declared, []


def _parse_package_lock(path: Path) -> tuple[list[Declared], list[Diagnostic]]:
    import json

    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return [], [Diagnostic(path=str(path), message="package-lock.json must be an object")]
    names: list[str] = []
    packages = data.get("packages")
    if isinstance(packages, dict):
        for key in packages:
            if not isinstance(key, str) or "node_modules/" not in key:
                continue
            name = key.rsplit("node_modules/", 1)[1]
            if name and "node_modules" not in name:
                names.append(name)
    elif isinstance(data.get("dependencies"), dict):
        _walk_lock_v1(data["dependencies"], names)
    declared = [
        Declared(name=name, ecosystem="npm", path=str(path), line=None) for name in names
    ]
    return declared, []


def _walk_lock_v1(table: dict, names: list[str]) -> None:
    for name, value in table.items():
        if isinstance(name, str):
            names.append(name)
        if isinstance(value, dict) and isinstance(value.get("dependencies"), dict):
            _walk_lock_v1(value["dependencies"], names)


def _names_from_text(
    text: str, path: str, default_ecosystem: str
) -> tuple[list[Declared], list[Diagnostic]]:
    declared: list[Declared] = []
    diagnostics: list[Diagnostic] = []
    for line_number, raw in enumerate(text.splitlines(), start=1):
        stripped = raw.split("#", 1)[0].strip()
        if not stripped:
            continue
        found, note = _one_name(stripped, default_ecosystem, path, line_number)
        if note:
            diagnostics.append(Diagnostic(path=path, message=f"line {line_number}: {note}"))
        declared.extend(found)
    return declared, diagnostics


def _one_name(
    raw: str,
    default_ecosystem: str,
    path: str | None,
    line: int | None,
) -> tuple[list[Declared], str | None]:
    ecosystem = default_ecosystem
    name = raw
    if raw.startswith(("pypi:", "npm:")):
        ecosystem, _, name = raw.partition(":")
    elif raw.startswith("both:"):
        ecosystem = "both"
        name = raw.split(":", 1)[1]
    name = name.strip()
    if not _plausible(name):
        return [], f"skipped {raw!r}"
    ecosystems = ["pypi", "npm"] if ecosystem == "both" else [ecosystem]
    return [
        Declared(name=name, ecosystem=item, path=path, line=line) for item in ecosystems
    ], None


def _plausible(name: str) -> bool:
    if not name or any(char.isspace() for char in name):
        return False
    if name.startswith("@"):
        scope, slash, rest = name[1:].partition("/")
        return bool(slash and scope and rest) and "/" not in rest
    return "/" not in name


def _find_line(text: str, name: str) -> int | None:
    quoted = (f'"{name}"', f"'{name}'")
    for line_number, line in enumerate(text.splitlines(), start=1):
        if any(token in line for token in quoted) or line.strip().startswith(name):
            return line_number
    return None


def _dedupe(declared: list[Declared]) -> list[Declared]:
    seen: set[tuple[str, str]] = set()
    unique: list[Declared] = []
    for item in declared:
        key = (item.ecosystem, item.name.lower())
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique
