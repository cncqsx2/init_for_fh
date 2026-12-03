#!/usr/bin/env python3
"""Repack distributions from a uv cache into wheel archives."""

from __future__ import annotations

import argparse
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from email.parser import Parser
from pathlib import Path


def discover_cache_dir() -> Path:
    configured = os.environ.get("UV_CACHE_DIR")
    if configured:
        return Path(configured).expanduser()

    uv = shutil.which("uv")
    if uv:
        result = subprocess.run(
            [uv, "cache", "dir"],
            check=False,
            capture_output=True,
            text=True,
        )
        if result.returncode == 0 and result.stdout.strip():
            return Path(result.stdout.strip()).expanduser()

    return Path.home() / ".cache" / "uv"


def find_distribution_roots(cache_dir: Path) -> list[tuple[Path, Path]]:
    if not cache_dir.is_dir():
        raise FileNotFoundError(f"uv cache directory does not exist: {cache_dir}")

    archive_dir = cache_dir / "archive-v0"
    search_dir = archive_dir if archive_dir.is_dir() else cache_dir
    roots: dict[Path, Path] = {}

    for dist_info in search_dir.rglob("*.dist-info"):
        if not dist_info.is_dir():
            continue
        metadata = dist_info / "METADATA"
        if metadata.is_file():
            roots.setdefault(dist_info.parent, dist_info)

    return sorted(roots.items(), key=lambda item: str(item[0]))


def distribution_label(dist_info: Path) -> str:
    metadata_path = dist_info / "METADATA"
    try:
        metadata = Parser().parsestr(metadata_path.read_text(errors="replace"))
        name = metadata.get("Name")
        version = metadata.get("Version")
        if name and version:
            return f"{name}=={version}"
    except (OSError, UnicodeError):
        pass
    return dist_info.name.removesuffix(".dist-info")


def resolve_wheel_command(args: argparse.Namespace) -> list[str]:
    candidates: list[list[str]] = []

    if args.wheel_command:
        candidates.append(shlex.split(args.wheel_command))
    elif args.python:
        candidates.append([args.python, "-m", "wheel"])
    else:
        candidates.append([sys.executable, "-m", "wheel"])
        wheel = shutil.which("wheel")
        if wheel:
            candidates.append([wheel])

    for command in candidates:
        try:
            result = subprocess.run(
                command + ["version"],
                check=False,
                capture_output=True,
                text=True,
            )
        except OSError:
            continue
        if result.returncode == 0:
            return command

    searched = ", ".join(" ".join(command) for command in candidates)
    raise RuntimeError(
        "Could not find a working wheel command. Install wheel or pass "
        f"--wheel-command explicitly. Tried: {searched}"
    )


def pack_distribution(
    wheel_command: list[str],
    root: Path,
    output_dir: Path,
    overwrite: bool,
) -> tuple[str, str]:
    with tempfile.TemporaryDirectory(prefix=".wheel-pack-", dir=output_dir) as temp:
        result = subprocess.run(
            wheel_command + ["pack", str(root), "-d", temp],
            check=False,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip()
            raise RuntimeError(detail or f"wheel pack exited with {result.returncode}")

        produced = sorted(Path(temp).glob("*.whl"))
        if len(produced) != 1:
            names = ", ".join(path.name for path in produced) or "nothing"
            raise RuntimeError(f"expected one wheel, found {names}")

        source = produced[0]
        destination = output_dir / source.name
        if destination.exists() and not overwrite:
            return "skipped", source.name

        if overwrite and destination.exists():
            destination.unlink()
        shutil.move(str(source), str(destination))
        return "exported", destination.name


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Repack unpacked distributions from a uv cache as wheels."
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
        help="list discovered distributions without generating wheels",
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
    cache_dir = (args.cache_dir or discover_cache_dir()).expanduser().resolve()
    output_dir = args.output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    try:
        distributions = find_distribution_roots(cache_dir)
    except (FileNotFoundError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    print(f"Cache: {cache_dir}")
    print(f"Distributions found: {len(distributions)}")

    if args.dry_run:
        for root, dist_info in distributions:
            print(f"{distribution_label(dist_info)}\t{root}")
        return 0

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

    for index, (root, dist_info) in enumerate(distributions, start=1):
        label = distribution_label(dist_info)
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
                print(f"[{index}/{len(distributions)}] {status}: {filename}")
        except (OSError, RuntimeError) as error:
            failures.append((label, str(root), str(error)))
            print(f"error: {label}: {error}", file=sys.stderr)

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
        f"failed={len(failures)}, output={output_dir}"
    )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
