#!/usr/bin/env python3
"""Export uv-cache wheels that belong to the current project."""

from __future__ import annotations

import argparse
import os
import re
import sys
import tomllib
from email.parser import Parser
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from export_uv_cache_wheels import (
    discover_cache_dir,
    find_distribution_roots,
    pack_distribution,
    resolve_wheel_command,
)

NORMALIZE_RE = re.compile(r"[-_.]+")
REQ_NAME_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)")
REQ_EXACT_RE = re.compile(
    r"^([A-Za-z0-9][A-Za-z0-9._-]*)\s*==\s*([^\\\s;#]+)"
)

Wanted = dict[tuple[str, str | None], str]


def normalize_name(name: str) -> str:
    return NORMALIZE_RE.sub("-", name).strip().lower()


def read_name_version(dist_info: Path) -> tuple[str, str] | None:
    metadata_path = dist_info / "METADATA"
    try:
        metadata = Parser().parsestr(metadata_path.read_text(errors="replace"))
        name = metadata.get("Name")
        version = metadata.get("Version")
        if name and version:
            return normalize_name(name), version.strip()
    except (OSError, UnicodeError):
        pass

    stem = dist_info.name.removesuffix(".dist-info")
    if "-" not in stem:
        return None
    name, version = stem.rsplit("-", 1)
    if not name or not version:
        return None
    return normalize_name(name), version


def find_venv(project_dir: Path, explicit: Path | None) -> Path | None:
    if explicit:
        venv = explicit.expanduser().resolve()
        if not venv.is_dir():
            raise FileNotFoundError(f"venv does not exist: {venv}")
        return venv

    for candidate in (project_dir / ".venv", project_dir / "venv"):
        if (candidate / "pyvenv.cfg").is_file():
            return candidate.resolve()

    virtual_env = os.environ.get("VIRTUAL_ENV")
    if virtual_env:
        candidate = Path(virtual_env).expanduser()
        if (candidate / "pyvenv.cfg").is_file():
            return candidate.resolve()

    prefix = Path(sys.prefix)
    if (prefix / "pyvenv.cfg").is_file():
        return prefix.resolve()

    return None


def find_site_packages(venv: Path) -> Path:
    matches = sorted(venv.glob("lib/python*/site-packages"))
    matches.extend(sorted(venv.glob("lib64/python*/site-packages")))
    windows = venv / "Lib" / "site-packages"
    if windows.is_dir():
        matches.append(windows)
    if not matches:
        raise FileNotFoundError(f"no site-packages under venv: {venv}")
    return matches[-1]


def packages_from_venv(venv: Path) -> Wanted:
    site_packages = find_site_packages(venv)
    wanted: Wanted = {}
    for dist_info in sorted(site_packages.glob("*.dist-info")):
        if not dist_info.is_dir():
            continue
        identity = read_name_version(dist_info)
        if identity is None:
            continue
        name, version = identity
        wanted[(name, version)] = f"{name}=={version}"
    if not wanted:
        raise FileNotFoundError(f"no installed distributions in {site_packages}")
    return wanted


def packages_from_uv_lock(lock_path: Path) -> Wanted:
    try:
        data = tomllib.loads(lock_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise RuntimeError(f"failed to read {lock_path}: {error}") from error

    wanted: Wanted = {}
    for package in data.get("package", []):
        name = package.get("name")
        version = package.get("version")
        if name and version:
            key_name = normalize_name(str(name))
            key_version = str(version).strip()
            wanted[(key_name, key_version)] = f"{key_name}=={key_version}"
    if not wanted:
        raise FileNotFoundError(f"no packages in lock file: {lock_path}")
    return wanted


def packages_from_requirements(path: Path) -> Wanted:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as error:
        raise RuntimeError(f"failed to read {path}: {error}") from error

    wanted: Wanted = {}
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("-"):
            continue
        if "://" in line or line.startswith("."):
            continue
        exact = REQ_EXACT_RE.match(line)
        if exact:
            name = normalize_name(exact.group(1))
            version = exact.group(2).strip()
            wanted[(name, version)] = f"{name}=={version}"
            continue
        named = REQ_NAME_RE.match(line)
        if named:
            name = normalize_name(named.group(1))
            wanted[(name, None)] = name
    if not wanted:
        raise FileNotFoundError(f"no package names in {path}")
    return wanted


def parse_exclude(raw: str | None) -> set[str]:
    if not raw:
        return set()
    return {normalize_name(part) for part in raw.split(",") if part.strip()}


def resolve_sources(
    project_dir: Path,
    explicit_venv: Path | None,
    explicit_lock: Path | None,
    requirements: list[Path],
) -> tuple[Path | None, Path | None, list[Path]]:
    lock_path = explicit_lock.expanduser().resolve() if explicit_lock else None
    reqs = [path.expanduser().resolve() for path in requirements]

    if explicit_venv or lock_path or reqs:
        venv = find_venv(project_dir, explicit_venv) if explicit_venv else None
        return venv, lock_path, reqs

    venv = find_venv(project_dir, None)
    if venv is not None:
        return venv, None, []

    default_lock = project_dir / "uv.lock"
    if default_lock.is_file():
        return None, default_lock.resolve(), []

    default_req = project_dir / "requirements.txt"
    if default_req.is_file():
        return None, None, [default_req.resolve()]

    raise FileNotFoundError(
        "no project packages found; pass --venv, --lock, or --requirements "
        f"(looked in {project_dir})"
    )


def collect_wanted(
    venv: Path | None,
    lock_path: Path | None,
    requirements: list[Path],
    exclude: set[str],
) -> tuple[Wanted, str]:
    wanted: Wanted = {}
    sources: list[str] = []

    if venv is not None:
        wanted.update(packages_from_venv(venv))
        sources.append(f"venv:{venv}")
    if lock_path is not None:
        wanted.update(packages_from_uv_lock(lock_path))
        sources.append(f"lock:{lock_path}")
    for req_path in requirements:
        wanted.update(packages_from_requirements(req_path))
        sources.append(f"requirements:{req_path}")

    if not wanted:
        raise FileNotFoundError("no project packages found in the given sources")

    if exclude:
        wanted = {
            key: label
            for key, label in wanted.items()
            if key[0] not in exclude
        }
        if not wanted:
            raise FileNotFoundError("all project packages were excluded")

    return wanted, ", ".join(sources)


def select_distributions(
    distributions: list[tuple[Path, Path]],
    wanted: Wanted,
    match: str,
) -> tuple[list[tuple[Path, Path, str, str]], list[str]]:
    wanted_versions: dict[str, set[str | None]] = {}
    for name, version in wanted:
        wanted_versions.setdefault(name, set()).add(version)

    selected: list[tuple[Path, Path, str, str]] = []
    seen: set[tuple[str, str]] = set()
    found_keys: set[tuple[str, str | None]] = set()

    for root, dist_info in distributions:
        identity = read_name_version(dist_info)
        if identity is None:
            continue
        name, version = identity
        if name not in wanted_versions:
            continue
        accepted = wanted_versions[name]
        version_ok = match == "name" or None in accepted or version in accepted
        if not version_ok or (name, version) in seen:
            continue
        seen.add((name, version))
        selected.append((root, dist_info, name, version))
        if (name, version) in wanted:
            found_keys.add((name, version))
        if (name, None) in wanted:
            found_keys.add((name, None))
        if match == "name":
            for wanted_version in accepted:
                found_keys.add((name, wanted_version))

    missing = [wanted[key] for key in wanted if key not in found_keys]
    selected.sort(key=lambda item: (item[2], item[3], str(item[0])))
    return selected, missing


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Repack uv-cache distributions that belong to the current project, "
            "instead of every package in the shared cache."
        )
    )
    parser.add_argument(
        "-p",
        "--project",
        type=Path,
        default=Path.cwd(),
        help="project directory (default: current directory)",
    )
    parser.add_argument(
        "--venv",
        type=Path,
        help="project virtualenv; default: <project>/.venv, <project>/venv, or VIRTUAL_ENV",
    )
    parser.add_argument(
        "--lock",
        type=Path,
        help="uv.lock path; used automatically when no venv is found",
    )
    parser.add_argument(
        "-r",
        "--requirements",
        type=Path,
        action="append",
        default=[],
        help="requirements file; may be passed more than once",
    )
    parser.add_argument(
        "--match",
        choices=("version", "name"),
        default="version",
        help="version: export the installed/locked version only; name: any cached version",
    )
    parser.add_argument(
        "--exclude",
        help="comma-separated package names to skip, for example pip,setuptools,wheel",
    )
    parser.add_argument(
        "--ignore-missing",
        action="store_true",
        help="do not fail when a project package is absent from the uv cache",
    )
    parser.add_argument(
        "-c",
        "--cache-dir",
        type=Path,
        help="uv cache directory; defaults to UV_CACHE_DIR, uv cache dir, or ~/.cache/uv",
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        default=Path.cwd() / "wheelhouse",
        help="directory for generated wheels (default: ./wheelhouse)",
    )
    parser.add_argument(
        "--wheel-command",
        help="wheel command or path, for example /opt/venv/bin/wheel",
    )
    parser.add_argument(
        "--python",
        help="Python executable containing the wheel module; ignored with --wheel-command",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="replace wheels with the same output filename",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="list matched and missing distributions without generating wheels",
    )
    parser.add_argument(
        "--report",
        type=Path,
        help="failure report path; defaults to <output-dir>/wheel-export-failures.txt",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="only print the final summary and errors",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    project_dir = args.project.expanduser().resolve()
    if not project_dir.is_dir():
        print(f"error: project directory does not exist: {project_dir}", file=sys.stderr)
        return 2

    try:
        venv, lock_path, requirements = resolve_sources(
            project_dir,
            args.venv,
            args.lock,
            args.requirements,
        )
        wanted, source = collect_wanted(
            venv,
            lock_path,
            requirements,
            parse_exclude(args.exclude),
        )
    except (FileNotFoundError, RuntimeError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    cache_dir = (args.cache_dir or discover_cache_dir()).expanduser().resolve()
    output_dir = args.output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    try:
        distributions = find_distribution_roots(cache_dir)
    except (FileNotFoundError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    selected, missing = select_distributions(distributions, wanted, args.match)

    print(f"Project: {project_dir}")
    print(f"Source: {source}")
    print(f"Wanted packages: {len(wanted)}")
    print(f"Cache: {cache_dir}")
    print(f"Cache distributions: {len(distributions)}")
    print(f"Matched: {len(selected)}")
    if missing:
        print(f"Missing from cache: {len(missing)}")

    if args.dry_run:
        for _root, dist_info, name, version in selected:
            print(f"matched\t{name}=={version}\t{dist_info.parent}")
        for label in missing:
            print(f"missing\t{label}")
        return 1 if missing and not args.ignore_missing else 0

    try:
        wheel_command = resolve_wheel_command(args)
    except RuntimeError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    report_path = (args.report or output_dir / "wheel-export-failures.txt").expanduser()
    if not report_path.is_absolute():
        report_path = output_dir / report_path

    exported = 0
    skipped = 0
    failures: list[tuple[str, str, str]] = []

    for index, (root, dist_info, name, version) in enumerate(selected, start=1):
        label = f"{name}=={version}"
        try:
            status, filename = pack_distribution(
                wheel_command,
                root,
                output_dir,
                args.overwrite,
            )
            if status == "exported":
                exported += 1
            else:
                skipped += 1
            if not args.quiet:
                print(f"[{index}/{len(selected)}] {status}: {filename}")
        except (OSError, RuntimeError) as error:
            failures.append((label, str(root), str(error)))
            print(f"error: {label}: {error}", file=sys.stderr)

    if missing:
        for label in missing:
            print(f"missing: {label}", file=sys.stderr)
            if not args.ignore_missing:
                failures.append((label, "-", "not found in uv cache"))

    if failures:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            "\n".join(
                f"{label}\t{root}\t{error}" for label, root, error in failures
            )
            + "\n",
            encoding="utf-8",
        )
        print(f"Failure report: {report_path}", file=sys.stderr)
    elif report_path.exists():
        report_path.unlink()

    print(
        f"Summary: exported={exported}, skipped={skipped}, "
        f"failed={len(failures)}, missing={len(missing)}, output={output_dir}"
    )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
