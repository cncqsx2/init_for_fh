#!/usr/bin/env python3
"""Read-only Linux disk-space scanner and cleanup advisor.

The program only scans and prints advice. It never deletes files and never
executes any of the cleanup commands it suggests.
"""

from __future__ import annotations

import argparse
import heapq
import json
import os
import shlex
import shutil
import stat
import sys
from dataclasses import asdict, dataclass
from typing import Iterator


DEFAULT_SKIPS = {"/dev", "/proc", "/run", "/sys"}


@dataclass(frozen=True)
class Entry:
    path: str
    bytes: int


@dataclass
class ScanResult:
    directories: list[Entry]
    files: list[Entry]
    errors: int
    files_seen: int
    directories_seen: int
    bytes_seen: int


@dataclass(frozen=True)
class AdviceRule:
    suffix: str
    label: str
    reason: str
    commands: tuple[str, ...]


RULES = (
    AdviceRule(
        "/.local/share/Trash",
        "Desktop trash",
        "Files here have already been moved to the trash.",
        ("gio trash --empty",),
    ),
    AdviceRule(
        "/.cache",
        "User application caches",
        "Most applications recreate cache data when needed.",
        ("du -sh {path}/* 2>/dev/null | sort -h", "rm -rf {path}/*"),
    ),
    AdviceRule(
        "/var/cache/apt/archives",
        "Downloaded APT packages",
        "APT keeps downloaded package files after installation.",
        ("sudo apt clean",),
    ),
    AdviceRule(
        "/var/cache/dnf",
        "DNF package cache",
        "DNF metadata and downloaded packages can be recreated.",
        ("sudo dnf clean all",),
    ),
    AdviceRule(
        "/var/cache/pacman/pkg",
        "Pacman package cache",
        "Old package versions may no longer be needed.",
        ("sudo paccache -r",),
    ),
    AdviceRule(
        "/var/lib/systemd/coredump",
        "System crash dumps",
        "Core dumps help diagnose crashes but can be very large.",
        ("coredumpctl list", "sudo coredumpctl purge"),
    ),
    AdviceRule(
        "/var/log/journal",
        "Systemd journal",
        "Old system logs can be limited by age or total size.",
        (
            "journalctl --disk-usage",
            "sudo journalctl --vacuum-time=14d",
            "sudo journalctl --vacuum-size=500M",
        ),
    ),
    AdviceRule(
        "/var/log",
        "System logs",
        "Large logs often reveal a noisy or broken service.",
        ("sudo du -ah {path} | sort -h | tail -30", "sudo journalctl --disk-usage"),
    ),
    AdviceRule(
        "/var/lib/docker",
        "Docker data",
        "Unused images, stopped containers, build cache, and volumes accumulate.",
        ("docker system df", "docker system prune", "docker volume ls"),
    ),
    AdviceRule(
        "/var/lib/containers",
        "Podman/container data",
        "Unused images, stopped containers, and volumes accumulate.",
        ("podman system df", "podman system prune", "podman volume ls"),
    ),
    AdviceRule(
        "/var/lib/snapd/snaps",
        "Snap packages",
        "Disabled revisions can remain after upgrades.",
        ("snap list --all",),
    ),
    AdviceRule(
        "/.local/share/flatpak",
        "Per-user Flatpak data",
        "Unused runtimes may remain after applications are removed.",
        ("flatpak uninstall --unused",),
    ),
    AdviceRule(
        "/var/lib/flatpak",
        "System Flatpak data",
        "Unused runtimes may remain after applications are removed.",
        ("flatpak uninstall --unused",),
    ),
    AdviceRule(
        "/tmp",
        "Temporary files",
        "Old temporary files may be left by applications.",
        ("find {path} -xdev -type f -printf '%s %p\\n' | sort -n | tail -30",),
    ),
    AdviceRule(
        "/var/tmp",
        "Persistent temporary files",
        "This area survives reboots, so stale files can accumulate.",
        ("find {path} -xdev -type f -printf '%s %p\\n' | sort -n | tail -30",),
    ),
)


class Frame:
    def __init__(self, path: str, iterator: Iterator[os.DirEntry[str]], size: int) -> None:
        self.path = path
        self.iterator = iterator
        self.size = size


def human_size(number: int) -> str:
    value = float(number)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB", "PiB"):
        if abs(value) < 1024 or unit == "PiB":
            return f"{int(value)} B" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    raise AssertionError("unreachable")


def allocated_size(info: os.stat_result) -> int:
    blocks = getattr(info, "st_blocks", 0)
    return blocks * 512 if blocks else info.st_size


def keep_largest(heap: list[tuple[int, str]], limit: int, size: int, path: str) -> None:
    item = (size, path)
    if len(heap) < limit:
        heapq.heappush(heap, item)
    elif item > heap[0]:
        heapq.heapreplace(heap, item)


def scan_tree(
    root: str,
    keep: int,
    one_filesystem: bool = True,
    skips: set[str] | None = None,
) -> ScanResult:
    skips = DEFAULT_SKIPS if skips is None else skips
    root_info = os.stat(root)
    root_device = root_info.st_dev
    directory_heap: list[tuple[int, str]] = []
    file_heap: list[tuple[int, str]] = []
    hardlinks_seen: set[tuple[int, int]] = set()
    errors = files_seen = directories_seen = bytes_seen = 0

    try:
        stack = [Frame(root, os.scandir(root), allocated_size(root_info))]
    except OSError as error:
        raise RuntimeError(f"cannot scan {root}: {error.strerror}") from error

    def finish_frame() -> None:
        nonlocal directories_seen, bytes_seen
        frame = stack.pop()
        frame.iterator.close()
        directories_seen += 1
        if frame.path == root:
            bytes_seen = frame.size
        else:
            keep_largest(directory_heap, keep, frame.size, frame.path)
        if stack:
            stack[-1].size += frame.size

    while stack:
        frame = stack[-1]
        try:
            child = next(frame.iterator)
        except StopIteration:
            finish_frame()
            continue
        except OSError:
            errors += 1
            finish_frame()
            continue

        child_path = child.path
        try:
            info = child.stat(follow_symlinks=False)
            mode = info.st_mode
            if stat.S_ISLNK(mode):
                continue
            if stat.S_ISDIR(mode):
                normalized = os.path.normpath(child_path)
                if normalized in skips:
                    continue
                if one_filesystem and info.st_dev != root_device:
                    continue
                try:
                    stack.append(Frame(child_path, os.scandir(child_path), allocated_size(info)))
                except OSError:
                    errors += 1
                continue
            if not stat.S_ISREG(mode):
                continue

            if info.st_nlink > 1:
                inode = (info.st_dev, info.st_ino)
                if inode in hardlinks_seen:
                    continue
                hardlinks_seen.add(inode)
            size = allocated_size(info)
            frame.size += size
            files_seen += 1
            keep_largest(file_heap, keep, size, child_path)
        except OSError:
            errors += 1

    return ScanResult(
        directories=[Entry(path, size) for size, path in sorted(directory_heap, reverse=True)],
        files=[Entry(path, size) for size, path in sorted(file_heap, reverse=True)],
        errors=errors,
        files_seen=files_seen,
        directories_seen=directories_seen,
        bytes_seen=bytes_seen,
    )


def matching_advice(directories: list[Entry]) -> list[tuple[Entry, AdviceRule]]:
    matches: list[tuple[Entry, AdviceRule]] = []
    for entry in directories:
        normalized = entry.path.rstrip("/")
        rule = next((rule for rule in RULES if normalized.endswith(rule.suffix)), None)
        if rule is not None:
            matches.append((entry, rule))
    return sorted(matches, key=lambda match: match[0].bytes, reverse=True)


def expand_command(template: str, target: str) -> str:
    return template.format(path=shlex.quote(target))


def print_text(root: str, result: ScanResult, top: int) -> None:
    usage = shutil.disk_usage(root)
    percent = usage.used / usage.total * 100 if usage.total else 0
    print(
        f"Disk containing {root}: {human_size(usage.used)} used of "
        f"{human_size(usage.total)} ({percent:.1f}%), {human_size(usage.free)} free"
    )
    print(
        f"Scanned {result.files_seen:,} files and {result.directories_seen:,} directories; "
        f"{result.errors:,} entries could not be read.\n"
    )

    print("BIGGEST DIRECTORIES (inspect these first)")
    for entry in result.directories[:top]:
        print(f"  {human_size(entry.bytes):>10}  {entry.path}")

    print("\nLARGEST FILES")
    for entry in result.files[:top]:
        print(f"  {human_size(entry.bytes):>10}  {entry.path}")

    print("\nCLEANUP OPPORTUNITIES (largest first)")
    advice = matching_advice(result.directories)[:top]
    if not advice:
        print("  No well-known cleanup locations appeared among the largest directories.")
    for entry, rule in advice:
        print(f"\n  {human_size(entry.bytes)}  {rule.label}: {entry.path}")
        print(f"    {rule.reason}")
        print("    Review, then choose a command if appropriate:")
        for command in rule.commands:
            print(f"      {expand_command(command, entry.path)}")

    if result.directories:
        largest = shlex.quote(result.directories[0].path)
        print("\nNEXT STEP")
        print("  Break down the largest interesting directory without crossing filesystems:")
        print(f"    sudo du -xhd1 {largest} 2>/dev/null | sort -h")
    print("\nNo files were changed. Suggested commands were printed, not executed.")


def print_json(root: str, result: ScanResult, top: int) -> None:
    usage = shutil.disk_usage(root)
    advice = [
        {
            "path": entry.path,
            "bytes": entry.bytes,
            "label": rule.label,
            "reason": rule.reason,
            "suggested_commands": [expand_command(command, entry.path) for command in rule.commands],
        }
        for entry, rule in matching_advice(result.directories)[:top]
    ]
    print(
        json.dumps(
            {
                "scan_root": root,
                "disk": {"total": usage.total, "used": usage.used, "free": usage.free},
                "scan": {
                    "files_seen": result.files_seen,
                    "directories_seen": result.directories_seen,
                    "bytes_seen": result.bytes_seen,
                    "errors": result.errors,
                },
                "biggest_directories": [asdict(entry) for entry in result.directories[:top]],
                "largest_files": [asdict(entry) for entry in result.files[:top]],
                "cleanup_opportunities": advice,
                "files_changed": False,
            },
            indent=2,
        )
    )


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Find the biggest disk-space users and print cleanup advice. Never deletes anything."
    )
    parser.add_argument("path", nargs="?", default="/", help="directory to scan (default: /)")
    parser.add_argument("-n", "--top", type=int, default=15, help="results per section")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    parser.add_argument(
        "--cross-filesystems",
        action="store_true",
        help="include mounted filesystems below PATH",
    )
    args = parser.parse_args(argv)
    if args.top < 1:
        parser.error("--top must be a positive integer")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    root = os.path.abspath(os.path.expanduser(args.path))
    if not os.path.isdir(root):
        print(f"error: not a directory: {root}", file=sys.stderr)
        return 2

    keep = max(args.top * 20, 200)
    skips = set() if args.cross_filesystems else DEFAULT_SKIPS
    try:
        result = scan_tree(root, keep, not args.cross_filesystems, skips)
    except (OSError, RuntimeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    if args.json:
        print_json(root, result, args.top)
    else:
        print_text(root, result, args.top)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
