# Free Space Advisor

`space_advisor.py` is a read-only Linux disk usage advisor. It scans a path,
shows the biggest directories and files first, recognizes common cleanup areas,
and prints commands you may choose to run after reviewing them.

It **never deletes files and never executes a suggested cleanup command**.

Requires Python 3.10 or newer; there are no third-party dependencies. The
original Node.js implementation remains available as `space-advisor.js`.

## Usage

```bash
python3 space_advisor.py /
```

If Python is managed by `uv` rather than installed system-wide, use
`uv run python space_advisor.py /` instead.

Scanning as your normal user is safest. Some protected directories will be
reported as unreadable. If you need a complete report, the scanner itself can
be run with `sudo`:

```bash
sudo python3 space_advisor.py / --top 25
```

Other examples:

```bash
# Scan only your home directory
python3 space_advisor.py ~

# Produce JSON for another tool
python3 space_advisor.py / --json > report.json

# Include filesystems mounted beneath the selected path
python3 space_advisor.py /mnt --cross-filesystems
```

By default the scan remains on the filesystem containing the selected path and
skips virtual system trees such as `/proc`, `/sys`, `/dev`, and `/run`. Symlinks
are not followed, and hard-linked files are counted once.

The reported cleanup commands are suggestions, not automatic decisions. Review
their target and consult the relevant program's documentation before running
them—especially commands using `sudo`, `rm`, `prune`, or `purge`.

## Test

```bash
uv run python -m unittest -v
```

The JavaScript version can still be tested with `npm test`.
