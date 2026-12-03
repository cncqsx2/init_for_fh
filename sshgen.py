#!/usr/bin/env python3
"""sshgen - CLI tool to generate scp/rsync file-transfer commands.

Mimics the PuTTY/PSCP command generator (index.html) but as a Python3 CLI.

Usage:
    sshgen.py set                 # set SSH connection info (saved to ~/.sshgen.conf)
    sshgen.py show                # show saved SSH connection info
    sshgen.py up [LOCAL] [REMOTE]   # upload local -> remote
    sshgen.py down [REMOTE] [LOCAL] # download remote -> local

Paths ending with '/' are treated as folders; scp automatically gets -r.

Security note:
    The password is stored in plaintext in ~/.sshgen.conf (chmod 600) and the
    generated commands necessarily contain it (via SSHPASS=... sshpass -e, so
    it does not appear in process arguments). Prefer SSH key authentication
    where possible; anyone who can read that config file or a copied command
    has the password.
"""

import argparse
import getpass
import os
import re
import shlex
import sys

CONFIG = os.path.join(os.path.expanduser("~"), ".sshgen.conf")
FIELDS = ("port", "user", "host", "pwd")


def parse_ssh(ssh_str):
    m = re.search(r"\bssh\s+(?:-p\s+(\d+))?\s*([^@\s]+)@(\S+)", ssh_str)
    if not m:
        sys.exit("[!] Cannot parse SSH string. Expected: ssh [-p <port>] <user>@<host>")
    return {"port": m.group(1) or "22", "user": m.group(2), "host": m.group(3)}


def load_config():
    cfg = {}
    if os.path.exists(CONFIG):
        with open(CONFIG) as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, _, v = line.partition("=")
                cfg[k.strip()] = v.strip()
    return cfg


def save_config(cfg):
    with open(CONFIG, "w") as f:
        f.write("# sshgen config (auto-generated)\n")
        for k in (
            "port",
            "user",
            "host",
            "pwd",
            "last_up_local",
            "last_up_remote",
            "last_down_remote",
            "last_down_local",
        ):
            f.write(f"{k}={cfg.get(k, '')}\n")
    try:
        os.chmod(CONFIG, 0o600)
    except OSError:
        pass


def require(cfg):
    missing = [k for k in FIELDS if not cfg.get(k)]
    if missing:
        sys.exit(
            "[!] SSH connection info missing (%s). Run: sshgen.py set"
            % ", ".join(missing)
        )


def is_dir(path):
    return path.endswith("/")


def remote_target(user, host, path):
    return f"{user}@{host}:{path}"


def print_cmd(label, cmd, note=""):
    print(f"\n  {label}")
    print(f"    {cmd}")
    if note:
        print(f"    # {note}")


def cmd_set(args):
    ssh_str = input("SSH connection string (ssh [-p port] user@host): ").strip()
    if not ssh_str:
        sys.exit("[!] Empty input.")
    pwd = getpass.getpass("Password: ")
    cfg = load_config()
    cfg.update(parse_ssh(ssh_str))
    cfg["pwd"] = pwd
    save_config(cfg)
    print(f"[*] Saved to {CONFIG} (permissions 600)")


def cmd_show(args):
    cfg = load_config()
    require(cfg)
    print(f"  user: {cfg['user']}")
    print(f"  host: {cfg['host']}")
    print(f"  port: {cfg['port']}")
    if getattr(args, "reveal", False):
        print(f"  pwd : {cfg['pwd']}")
        print("  # warning: password printed in plaintext; it may stay in terminal scrollback / logs")
    else:
        # Default: never print the plaintext password (terminal scrollback, screenshots,
        # shared logs). Use `show --reveal` only when you really need to see it.
        print(f"  pwd : ******** (saved, {len(cfg['pwd'])} chars; use 'show --reveal' to display)")


def ask(label, default):
    if default:
        v = input(f"{label} [{default}]: ").strip()
        return v or default
    v = input(f"{label}: ").strip()
    while not v:
        v = input(f"{label}: ").strip()
    return v


def gen_upload(cfg, local, remote_path):
    note = (
        "source path ends with '/', detected as folder -> added -r"
        if is_dir(local)
        else ""
    )
    print_cmd(
        "scp (upload, local -> remote):",
        f'SSHPASS={shlex.quote(cfg["pwd"])} sshpass -e scp {"-r " if is_dir(local) else ""}-P {cfg["port"]} "{local}" {remote_target(cfg["user"], cfg["host"], remote_path)}',
        note,
    )
    print_cmd(
        "rsync (upload, local -> remote):",
        f'SSHPASS={shlex.quote(cfg["pwd"])} sshpass -e rsync -avz --progress -e "ssh -p {cfg["port"]}" "{local}" {remote_target(cfg["user"], cfg["host"], remote_path)}',
        "rsync with -a already copies folders recursively",
    )


def gen_download(cfg, remote_path, local):
    flag = " (folder detected, add -r)" if is_dir(remote_path) else ""
    print_cmd(
        "scp (download, remote -> local):",
        f'SSHPASS={shlex.quote(cfg["pwd"])} sshpass -e scp {"-r " if is_dir(remote_path) else ""}-P {cfg["port"]} {remote_target(cfg["user"], cfg["host"], remote_path)} "{local}"',
        f"path ends with '/'{flag}",
    )
    print_cmd(
        "rsync (download, remote -> local):",
        f'SSHPASS={shlex.quote(cfg["pwd"])} sshpass -e rsync -avz --progress -e "ssh -p {cfg["port"]}" {remote_target(cfg["user"], cfg["host"], remote_path)} "{local}"',
        "rsync with -a already copies folders recursively",
    )


def cmd_up(args):
    cfg = load_config()
    require(cfg)
    local = args.src if args.src else ask("Local source path", cfg.get("last_up_local"))
    remote_path = (
        args.dst
        if args.dst
        else ask("Remote destination path", cfg.get("last_up_remote"))
    )
    cfg["last_up_local"] = local
    cfg["last_up_remote"] = remote_path
    save_config(cfg)
    gen_upload(cfg, local, remote_path)


def cmd_down(args):
    cfg = load_config()
    require(cfg)
    remote_path = (
        args.src if args.src else ask("Remote source path", cfg.get("last_down_remote"))
    )
    local = (
        args.dst
        if args.dst
        else ask("Local destination path", cfg.get("last_down_local"))
    )
    cfg["last_down_remote"] = remote_path
    cfg["last_down_local"] = local
    save_config(cfg)
    gen_download(cfg, remote_path, local)


def main():
    parser = argparse.ArgumentParser(
        description="Generate scp/rsync commands from an SSH connection."
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("set", help="set SSH connection info (interactive)")
    p_show = sub.add_parser("show", help="show saved SSH connection info (password masked by default)")
    p_show.add_argument("--reveal", action="store_true", help="print the saved password in plaintext")

    p_up = sub.add_parser("up", help="upload local -> remote")
    p_up.add_argument("src", nargs="?", help="local source path")
    p_up.add_argument("dst", nargs="?", help="remote destination path")

    p_down = sub.add_parser("down", help="download remote -> local")
    p_down.add_argument("src", nargs="?", help="remote source path")
    p_down.add_argument("dst", nargs="?", help="local destination path")

    args = parser.parse_args()
    {"set": cmd_set, "show": cmd_show, "up": cmd_up, "down": cmd_down}[args.cmd](args)


if __name__ == "__main__":
    main()
