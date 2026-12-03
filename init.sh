#!/usr/bin/env bash
set -euo pipefail
#
# init.sh - 初始化一台 (Debian/Ubuntu) 机器的常用工具
#
# 可安装组件 (共 8 个):
#   系统级 (需要 sudo): tmux / jq / docker
#   用户级 (不需要 sudo, 装在 $HOME 下): uv / nvm / node / codex / opencode
#
# 选择性安装:
#   ./init.sh                              # 默认: 安装全部组件 (与旧版行为一致)
#   ./init.sh --only docker                # 只装 Docker
#   ./init.sh --only codex                 # 只装 Codex (见下方依赖说明)
#   ./init.sh --only docker,codex          # 只装 Docker + Codex (逗号分隔, 可多次 --only)
#   ./init.sh docker codex                 # 同上: 组件名也可直接当位置参数写
#   ./init.sh --only system                # 只装系统级组: tmux + jq + docker
#   ./init.sh --only user                  # 只装用户级组: uv + nvm + node + codex + opencode
#   ./init.sh --skip tmux,opencode         # 装全部, 但跳过 tmux 和 opencode
#   ./init.sh --list                       # 列出全部组件名 / 分组 / 依赖关系后退出
#   ./init.sh --dry-run --only codex       # 只打印安装计划 (含自动补上的依赖), 不真正安装
#   ./init.sh --interactive                # 交互式输入要安装的组件 (回车 = 全部)
#
# 依赖关系 (选择某个组件时, 它依赖的组件会被自动一起安装, 无需手动选):
#   node     -> nvm                  (node 只能经 nvm 安装)
#   codex    -> node + nvm           (仅当安装方式为 npm 或 auto 时; auto 要保留 npm 回退就必须有 node)
#   opencode -> node + nvm           (同上)
#   codex / opencode 若指定 --codex-method curl / --opencode-method curl, 则不依赖 node,
#              只装它本身 (另需 curl, 无 sudo 时用系统已有的 curl, 有 sudo 且缺 curl 时 apt 补装)。
#   uv / nvm -> 需要 curl (同上, 脚本会自动处理, 不算一个可选组件)
#   docker / tmux / jq -> 需要 sudo (apt), 无其它组件依赖
#   若用 --skip 显式跳过了某个必需依赖 (如 --only codex --skip node 且 codex 走 npm/auto),
#   脚本会直接报错并说明怎么改, 不会装到一半才失败。
#
# 两种场景:
#   1) 有 sudo: 当前普通用户能用 sudo 执行 apt-get 等系统级操作
#   2) 无 sudo: 跳过所有需要 root 的步骤 (tmux / jq 的 apt 安装、Docker),
#              只安装不需要 root 的用户级工具。选择了系统级组件但无 sudo 时,
#              该组件会被 [skip-no-sudo] 跳过, 不影响其它已选组件。
#
# 用法:
#   ./init.sh --mode auto        # 自动检测有没有 sudo (默认)
#   ./init.sh --mode sudo        # 强制有 sudo 模式 (检测不到 sudo 时直接报错退出)
#   ./init.sh --mode user        # 强制无 sudo / 纯用户级模式 (别名: --without-sudo / --user-only / --no-sudo)
#   ./init.sh --with-sudo        # 强制有 sudo 模式的别名
#   ./init.sh --help
#
# codex / opencode 的安装方式 (与 --mode 的 sudo/user 无关, 两者都是用户级安装):
#   默认 auto: 优先用官方 curl 安装脚本 (独立二进制, 不依赖 Node/nvm 的版本),
#              curl 安装失败或装完找不到命令时, 自动回退到 npm 安装。
#   ./init.sh --force-npm        # 强制用 npm 安装 codex / opencode (不尝试 curl, 也不回退)
#   ./init.sh --force-curl       # 强制用 curl 安装 (失败不回退 npm)
#   ./init.sh --tools-method auto|curl|npm   # 同上, 一次设定两个工具
#   ./init.sh --codex-method npm            # 只单独设定 codex
#   ./init.sh --opencode-method curl        # 只单独设定 opencode
#
# 说明:
#   - 所有步骤都是幂等的: 已安装的工具会 [skip] (不分当初用哪种方式装的), 重复运行不会重复安装。
#   - 单个步骤失败会打印 [warn] 并继续后面的步骤, 最后如有失败会以非 0 退出, 方便看出哪一步出了问题。

MODE="auto"
TOOLS_METHOD="auto"
CODEX_METHOD=""
OPENCODE_METHOD=""
ONLY_LIST=""
SKIP_LIST=""
DRY_RUN=0
INTERACTIVE=0
LIST_ONLY=0
ALL_COMPONENTS="tmux jq docker uv nvm node codex opencode"

usage() {
  # 打印文件头注释 (第 3 行起, 到第一行非注释为止), 注释改长改短都不用同步改这里
  awk 'NR<3 {next} /^#/ {sub(/^# ?/, ""); print; next} {exit}' "$0"
}

while [ $# -gt 0 ]; do
  case "$1" in
    --mode)
      [ $# -ge 2 ] || { echo "错误: --mode 需要参数 auto|sudo|user" >&2; exit 2; }
      MODE="$2"; shift 2 ;;
    --mode=*) MODE="${1#--mode=}"; shift ;;
    --with-sudo) MODE="sudo"; shift ;;
    --without-sudo|--user-only|--no-sudo) MODE="user"; shift ;;
    --force-npm) TOOLS_METHOD="npm"; shift ;;
    --force-curl) TOOLS_METHOD="curl"; shift ;;
    --tools-method)
      [ $# -ge 2 ] || { echo "错误: --tools-method 需要参数 auto|curl|npm" >&2; exit 2; }
      TOOLS_METHOD="$2"; shift 2 ;;
    --tools-method=*) TOOLS_METHOD="${1#--tools-method=}"; shift ;;
    --codex-method)
      [ $# -ge 2 ] || { echo "错误: --codex-method 需要参数 auto|curl|npm" >&2; exit 2; }
      CODEX_METHOD="$2"; shift 2 ;;
    --codex-method=*) CODEX_METHOD="${1#--codex-method=}"; shift ;;
    --opencode-method)
      [ $# -ge 2 ] || { echo "错误: --opencode-method 需要参数 auto|curl|npm" >&2; exit 2; }
      OPENCODE_METHOD="$2"; shift 2 ;;
    --opencode-method=*) OPENCODE_METHOD="${1#--opencode-method=}"; shift ;;
    --only)
      [ $# -ge 2 ] || { echo "错误: --only 需要参数, 如 --only docker,codex" >&2; exit 2; }
      ONLY_LIST="${ONLY_LIST:+$ONLY_LIST,}$2"; shift 2 ;;
    --only=*) ONLY_LIST="${ONLY_LIST:+$ONLY_LIST,}${1#--only=}"; shift ;;
    --select)  # --only 的别名
      [ $# -ge 2 ] || { echo "错误: --select 需要参数, 如 --select docker,codex" >&2; exit 2; }
      ONLY_LIST="${ONLY_LIST:+$ONLY_LIST,}$2"; shift 2 ;;
    --select=*) ONLY_LIST="${ONLY_LIST:+$ONLY_LIST,}${1#--select=}"; shift ;;
    --skip|--exclude)
      [ $# -ge 2 ] || { echo "错误: --skip 需要参数, 如 --skip tmux,opencode" >&2; exit 2; }
      SKIP_LIST="${SKIP_LIST:+$SKIP_LIST,}$2"; shift 2 ;;
    --skip=*) SKIP_LIST="${SKIP_LIST:+$SKIP_LIST,}${1#--skip=}"; shift ;;
    --exclude=*) SKIP_LIST="${SKIP_LIST:+$SKIP_LIST,}${1#--exclude=}"; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    --list) LIST_ONLY=1; shift ;;
    -i|--interactive) INTERACTIVE=1; shift ;;
    tmux|jq|docker|uv|nvm|node|codex|opencode|all|system|user)
      # 组件名 / 分组名直接当位置参数: ./init.sh docker codex
      ONLY_LIST="${ONLY_LIST:+$ONLY_LIST,}$1"; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "错误: 未知参数: $1 (用 --help 看用法)" >&2; exit 2 ;;
  esac
done

case "$MODE" in
  auto|sudo|user) ;;
  *) echo "错误: --mode 只能是 auto|sudo|user, 收到: $MODE" >&2; exit 2 ;;
esac

for _m in "$TOOLS_METHOD" "$CODEX_METHOD" "$OPENCODE_METHOD"; do
  case "$_m" in
    ""|auto|curl|npm) ;;
    *) echo "错误: --tools-method/--codex-method/--opencode-method 只能是 auto|curl|npm, 收到: $_m" >&2; exit 2 ;;
  esac
done
# 单独设定的优先于统一设定; 没单独设定的用统一设定 (默认 auto)
CODEX_METHOD="${CODEX_METHOD:-$TOOLS_METHOD}"
OPENCODE_METHOD="${OPENCODE_METHOD:-$TOOLS_METHOD}"
echo "[tools] codex 安装方式: $CODEX_METHOD, opencode 安装方式: $OPENCODE_METHOD (auto = curl 优先, 失败回退 npm)"

# ---------------------------------------------------------------------------
# 组件选择: 解析 --only / --skip / 位置参数 / 交互输入, 展开分组, 补齐依赖
# ---------------------------------------------------------------------------
# 集合用空格分隔的字符串表示; add_unique 输出追加后的新字符串
list_contains() { case " $1 " in *" $2 "*) return 0 ;; *) return 1 ;; esac; }
add_unique() {
  if list_contains "$1" "$2"; then printf '%s' "$1"; else printf '%s' "${1:+$1 }$2"; fi
}

# 把逗号/空格分隔的输入展开成组件集合; 分组 all/system/user 在这里展开; 未知名字直接报错
expand_components() {
  local raw="$1" out="" tok norm comp
  raw="${raw//,/ }"
  for tok in $raw; do
    norm="$(printf '%s' "$tok" | tr '[:upper:]' '[:lower:]')"
    case "$norm" in
      nodejs|node.js) norm="node" ;;
      open-code) norm="opencode" ;;
    esac
    case "$norm" in
      all)    for comp in $ALL_COMPONENTS; do out="$(add_unique "$out" "$comp")"; done ;;
      system) for comp in tmux jq docker; do out="$(add_unique "$out" "$comp")"; done ;;
      user)   for comp in uv nvm node codex opencode; do out="$(add_unique "$out" "$comp")"; done ;;
      tmux|jq|docker|uv|nvm|node|codex|opencode) out="$(add_unique "$out" "$norm")" ;;
      "") ;;
      *) echo "错误: 未知组件名: $tok (可用: $ALL_COMPONENTS, 或分组 all/system/user; 用 --list 查看)" >&2; exit 2 ;;
    esac
  done
  printf '%s' "$out"
}

if [ "$LIST_ONLY" -eq 1 ]; then
  cat <<'EOF'
组件 (canonical 顺序即安装顺序):
  tmux      系统级, 需 sudo (apt)   无依赖
  jq        系统级, 需 sudo (apt)   无依赖
  docker    系统级, 需 sudo (apt)   无依赖 (其 apt 前置包由 Docker 步骤自己处理)
  uv        用户级                  需要 curl
  nvm       用户级                  需要 curl
  node      用户级                  依赖: nvm
  codex     用户级                  依赖: node+nvm (method=curl 时无此依赖); 需要 curl
  opencode  用户级                  依赖: node+nvm (method=curl 时无此依赖); 需要 curl
分组:
  all     = 全部 8 个组件
  system  = tmux jq docker
  user    = uv nvm node codex opencode
示例:
  ./init.sh --only docker
  ./init.sh --only docker,codex
  ./init.sh docker codex
  ./init.sh --only codex --codex-method curl   # 只装 codex 本体, 不装 node/nvm
  ./init.sh --skip tmux,opencode
  ./init.sh --dry-run --only codex
EOF
  exit 0
fi

if [ "$INTERACTIVE" -eq 1 ] && [ -z "$ONLY_LIST" ]; then
  printf '可安装组件: %s (分组: all/system/user)\n' "$ALL_COMPONENTS" >&2
  printf '输入要安装的组件 (逗号或空格分隔, 回车 = 全部): ' >&2
  read -r _input || _input=""
  [ -n "$_input" ] && ONLY_LIST="$_input"
fi

SELECTED_SET="$(expand_components "$ONLY_LIST")"
SKIPPED_SET="$(expand_components "$SKIP_LIST")"
if [ -z "$SELECTED_SET" ]; then
  # 没用 --only: 默认全部, 再减去 --skip 的部分 (--skip 单独用就是这个语义, 不算冲突)
  for _c in $ALL_COMPONENTS; do
    if ! list_contains "$SKIPPED_SET" "$_c"; then SELECTED_SET="$(add_unique "$SELECTED_SET" "$_c")"; fi
  done
else
  # 用了 --only 又对同一组件 --skip, 是自相矛盾的输入, 直接报错说清楚
  for _c in $SELECTED_SET; do
    if list_contains "$SKIPPED_SET" "$_c"; then
      echo "错误: 组件 $_c 同时出现在 --only 和 --skip 中, 请只保留一边。" >&2; exit 2
    fi
  done
fi

# 补齐依赖; 若依赖被 --skip 显式跳过则报错, 不留到安装中途才失败
AUTO_ADDED=""
add_dep() {  # $1=依赖组件 $2=需要它的组件 $3=改法提示
  if list_contains "$SKIPPED_SET" "$1"; then
    echo "错误: $2 依赖 $1, 但 $1 被 --skip 跳过了。$3" >&2; exit 2
  fi
  if ! list_contains "$RESOLVED_SET" "$1"; then
    RESOLVED_SET="$(add_unique "$RESOLVED_SET" "$1")"
    AUTO_ADDED="$(add_unique "$AUTO_ADDED" "$1")"
  fi
}
RESOLVED_SET="$SELECTED_SET"
if list_contains "$RESOLVED_SET" "codex" && [ "$CODEX_METHOD" != "curl" ]; then
  add_dep "node" "codex" "如不想装 node, 请改用: --only codex --codex-method curl (纯 curl 安装不依赖 node), 或去掉 --skip node。"
fi
if list_contains "$RESOLVED_SET" "opencode" && [ "$OPENCODE_METHOD" != "curl" ]; then
  add_dep "node" "opencode" "如不想装 node, 请改用: --only opencode --opencode-method curl (纯 curl 安装不依赖 node), 或去掉 --skip node。"
fi
if list_contains "$RESOLVED_SET" "node"; then
  add_dep "nvm" "node" "node 只能经 nvm 安装, 请去掉 --skip nvm。"
fi

# 按 canonical 顺序排序 (依赖天然在被依赖者前面: nvm 在 node 前, node 在 codex/opencode 前)
ORDERED_SET=""
for _c in $ALL_COMPONENTS; do
  if list_contains "$RESOLVED_SET" "$_c"; then ORDERED_SET="$(add_unique "$ORDERED_SET" "$_c")"; fi
done
RESOLVED_SET="$ORDERED_SET"

# 哪些组件这次不装 (报告用)
NOT_SELECTED_SET=""
for _c in $ALL_COMPONENTS; do
  if ! list_contains "$RESOLVED_SET" "$_c"; then NOT_SELECTED_SET="$(add_unique "$NOT_SELECTED_SET" "$_c")"; fi
done

# uv / nvm / codex / opencode 的安装脚本需要 curl; docker 步骤内部会自己 apt 装 curl, 不走这一步
NEED_CURL=0
for _c in uv nvm codex opencode; do
  if list_contains "$RESOLVED_SET" "$_c"; then NEED_CURL=1; fi
done

want() { list_contains "$RESOLVED_SET" "$1"; }

echo "[plan] 本次安装: $RESOLVED_SET"
if [ -n "$AUTO_ADDED" ]; then
  echo "[plan] 其中自动补上的依赖: $AUTO_ADDED"
fi
if [ -n "$NOT_SELECTED_SET" ]; then
  echo "[plan] 本次不安装: $NOT_SELECTED_SET"
fi

if [ "$DRY_RUN" -eq 1 ]; then
  echo "[dry-run] 只打印计划, 不执行安装。"
  for _c in $RESOLVED_SET; do
    case "$_c" in
      tmux|jq|docker) echo "[dry-run]   $_c (系统级, 需要 sudo)" ;;
      *) echo "[dry-run]   $_c (用户级)" ;;
    esac
  done
  if [ "$NEED_CURL" -eq 1 ]; then
    echo "[dry-run]   + 前置: 确保 curl 可用 (已装则跳过; 有 sudo 且缺失时 apt 补装)"
  fi
  echo "[dry-run] codex 方式: $CODEX_METHOD, opencode 方式: $OPENCODE_METHOD"
  exit 0
fi

# ---------------------------------------------------------------------------
# sudo 检测
# ---------------------------------------------------------------------------
# HAS_SUDO=1: 可以用 root 权限执行命令, SUDO 为 "sudo" (普通用户) 或 "" (本身就是 root)
# HAS_SUDO=0: 不能, 所有系统级步骤跳过
HAS_SUDO=0
SUDO=""

detect_sudo() {
  if [ "$(id -u)" -eq 0 ]; then
    HAS_SUDO=1; SUDO=""; return 0
  fi
  if ! command -v sudo >/dev/null 2>&1; then
    HAS_SUDO=0; SUDO=""; return 0
  fi
  if sudo -n true 2>/dev/null; then
    HAS_SUDO=1; SUDO="sudo"; return 0
  fi
  # sudo 需要密码: 只有交互终端才尝试输一次密码; 非交互环境直接判定无 sudo, 避免卡住
  if [ -t 0 ] && sudo -v 2>/dev/null; then
    HAS_SUDO=1; SUDO="sudo"; return 0
  fi
  HAS_SUDO=0; SUDO=""
}

case "$MODE" in
  user)
    HAS_SUDO=0; SUDO=""
    echo "[mode] user (无 sudo): 已选的系统级组件 (apt / Docker) 将跳过, 只装已选的用户级工具"
    ;;
  sudo)
    detect_sudo
    if [ "$HAS_SUDO" -ne 1 ]; then
      echo "错误: --mode sudo 要求当前用户能用 sudo, 但检测不到可用 sudo。" >&2
      echo "       请确认已安装 sudo 且当前用户在 sudoers 中, 或改用: ./init.sh --mode user" >&2
      exit 1
    fi
    echo "[mode] sudo (有 sudo): 已选组件全部可安装 (含 apt 包和 Docker)"
    ;;
  auto)
    detect_sudo
    if [ "$HAS_SUDO" -eq 1 ]; then
      echo "[mode] auto -> sudo (检测到可用 sudo): 已选组件全部可安装 (含 apt 包和 Docker)"
    else
      echo "[mode] auto -> user (未检测到可用 sudo): 已选的系统级组件将跳过, 只装已选的用户级工具"
    fi
    ;;
esac

if [ "$HAS_SUDO" -eq 1 ] && [ -n "$SUDO" ]; then
  sudo -v 2>/dev/null || true
fi

skip_no_sudo() {
  echo "[skip-no-sudo] $1 需要 sudo/root 权限, 当前为无 sudo 模式, 已跳过"
}

# ---------------------------------------------------------------------------
# apt 辅助: apt-get update 在一次运行中只执行一次 (除非中途加了新仓库)
# ---------------------------------------------------------------------------
APT_UPDATED=0
apt_update_once() {
  if [ "$APT_UPDATED" -eq 0 ]; then
    echo "[apt] apt-get update"
    $SUDO apt-get update
    APT_UPDATED=1
  fi
}

install_apt_pkg() {
  local pkg="$1" cmd="${2:-$1}"
  if command -v "$cmd" >/dev/null 2>&1; then
    echo "[skip] $pkg already installed"
  else
    echo "[install] $pkg (apt)"
    apt_update_once || return 1
    $SUDO apt-get install -y "$pkg"
  fi
}

# ---------------------------------------------------------------------------
# 系统级工具 (需要 sudo): tmux / jq
# ---------------------------------------------------------------------------
install_tmux() {
  if command -v tmux >/dev/null 2>&1; then
    echo "[skip] tmux already installed: $(tmux -V)"
  elif [ "$HAS_SUDO" -ne 1 ]; then
    skip_no_sudo "tmux"
  else
    install_apt_pkg tmux tmux && echo "[ok] tmux: $(tmux -V)"
  fi
}

install_jq() {
  if command -v jq >/dev/null 2>&1; then
    echo "[skip] jq already installed: $(jq --version)"
  elif [ "$HAS_SUDO" -ne 1 ]; then
    skip_no_sudo "jq"
  else
    install_apt_pkg jq jq && echo "[ok] jq: $(jq --version)"
  fi
}

# 有 sudo 且缺 curl 时先用 apt 补上 (nvm/uv/docker 的安装脚本都要用 curl)
ensure_curl() {
  if command -v curl >/dev/null 2>&1; then
    return 0
  fi
  if [ "$HAS_SUDO" -eq 1 ] && command -v apt-get >/dev/null 2>&1; then
    echo "[install] curl + ca-certificates (apt, 其他安装步骤的前置依赖)"
    apt_update_once
    $SUDO apt-get install -y curl ca-certificates
  fi
  command -v curl >/dev/null 2>&1
}

# ---------------------------------------------------------------------------
# 系统级工具 (需要 sudo): Docker
# 安装方式: Docker 官方 apt 仓库 (docker-ce), 适用于 Debian / Ubuntu 及其衍生版。
# 非 apt 系统则跳过并提示手动安装。
# ---------------------------------------------------------------------------
install_docker() {
  if command -v docker >/dev/null 2>&1; then
    echo "[skip] docker already installed: $(docker --version 2>/dev/null || echo unknown)"
    return 0
  fi
  if [ "$HAS_SUDO" -ne 1 ]; then
    skip_no_sudo "docker"
    echo "       提示: Docker 守护进程需要 root。如需免 root, 可在有管理员配合时考虑 Rootless Docker:"
    echo "             https://docs.docker.com/engine/security/rootless/"
    return 0
  fi
  if ! command -v apt-get >/dev/null 2>&1; then
    echo "[skip] 当前系统不是 apt 系 (无 apt-get), 跳过 Docker 安装, 请按官方文档手动安装: https://docs.docker.com/engine/install/"
    return 0
  fi
  if [ ! -r /etc/os-release ]; then
    echo "[skip] 无法读取 /etc/os-release 确认发行版, 跳过 Docker 安装"
    return 0
  fi

  # shellcheck disable=SC1091
  . /etc/os-release
  local distro="${ID:-}"
  case "$distro" in
    debian|ubuntu) ;;
    *)
      case " ${ID_LIKE:-} " in
        *" ubuntu "*) distro="ubuntu" ;;
        *" debian "*) distro="debian" ;;
        *)
          echo "[skip] 不支持用 Docker 官方 apt 仓库安装的发行版: ${ID:-unknown}, 请手动安装: https://docs.docker.com/engine/install/"
          return 0
          ;;
      esac
      ;;
  esac
  if [ -z "${VERSION_CODENAME:-}" ]; then
    echo "[skip] /etc/os-release 中没有 VERSION_CODENAME, 跳过 Docker 安装"
    return 0
  fi

  echo "[install] docker (Docker 官方 apt 仓库, 发行版: $distro $VERSION_CODENAME)"
  apt_update_once || return 1
  $SUDO apt-get install -y ca-certificates curl || return 1
  $SUDO install -m 0755 -d /etc/apt/keyrings || return 1
  $SUDO curl -fsSL "https://download.docker.com/linux/${distro}/gpg" -o /etc/apt/keyrings/docker.asc || return 1
  $SUDO chmod a+r /etc/apt/keyrings/docker.asc || return 1
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/${distro} ${VERSION_CODENAME} stable" \
    | $SUDO tee /etc/apt/sources.list.d/docker.list >/dev/null || return 1
  APT_UPDATED=0
  apt_update_once || return 1
  $SUDO apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin || return 1

  if [ "$(id -u)" -ne 0 ]; then
    $SUDO usermod -aG docker "$USER"
    echo "[ok] 已把用户 $USER 加入 docker 组, 重新登录后可免 sudo 使用 docker (或临时执行: newgrp docker)"
  fi
  if command -v systemctl >/dev/null 2>&1; then
    $SUDO systemctl enable --now docker 2>/dev/null || echo "[warn] systemctl 启动 docker 失败 (可能不在 systemd 环境), 请手动启动 dockerd"
  fi
  echo "[ok] docker: $(docker --version 2>/dev/null || echo '已安装, 版本读取失败')"
  docker compose version 2>/dev/null | sed 's/^/[ok] /' || true
}

# ---------------------------------------------------------------------------
# 用户级工具 (不需要 sudo, 两种模式都会安装): uv / nvm / node / codex / opencode
# ---------------------------------------------------------------------------
install_uv() {
  if [ -x "$HOME/.local/bin/uv" ] || command -v uv >/dev/null 2>&1; then
    echo "[skip] uv already installed"
  else
    echo "[install] uv"
    curl -LsSf https://astral.sh/uv/install.sh | sh
    # shellcheck disable=SC1091
    [ -f "$HOME/.local/bin/env" ] && source "$HOME/.local/bin/env" || true
  fi
}

load_nvm() {
  export NVM_DIR="${NVM_DIR:-$HOME/.nvm}"
  # shellcheck disable=SC1091
  [ -s "$NVM_DIR/nvm.sh" ] && source "$NVM_DIR/nvm.sh" || true
}

install_nvm() {
  export NVM_DIR="${NVM_DIR:-$HOME/.nvm}"
  if [ -s "$NVM_DIR/nvm.sh" ]; then
    echo "[skip] nvm already installed"
  else
    echo "[install] nvm"
    curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.4/install.sh | bash
  fi
  load_nvm
}

install_node() {
  load_nvm
  if command -v node >/dev/null 2>&1; then
    echo "[skip] node already installed: $(node -v)"
    return 0
  fi
  if ! command -v nvm >/dev/null 2>&1; then
    echo "[warn] nvm 不可用, 无法安装 node (codex / opencode 走 curl 时不依赖 node, 不受影响; 回退 npm 时才需要 node)"
    return 1
  fi
  echo "[install] node (via nvm: nvm install node)"
  nvm install node
  nvm use node
  nvm alias default node >/dev/null 2>&1 || true
  echo "[ok] node: $(node -v), npm: $(npm -v)"
}

install_npm_global() {
  local pkg="$1"
  load_nvm
  if ! command -v npm >/dev/null 2>&1; then
    echo "[warn] npm 不可用, 跳过 $pkg"
    return 1
  fi
  if npm ls -g --depth=0 "$pkg" >/dev/null 2>&1; then
    echo "[skip] npm global ${pkg} already installed"
  else
    echo "[install] npm global ${pkg}"
    npm install -g "$pkg"
  fi
}

# ---------------------------------------------------------------------------
# codex / opencode: curl 优先 (官方独立安装脚本), 失败回退 npm
#   method=auto: 先 curl, 失败 (含装完找不到命令) 则回退 npm
#   method=curl: 只用 curl, 失败不回退
#   method=npm:  只用 npm (即 --force-npm), 不尝试 curl
# curl 版是独立二进制, 装在 $HOME 下, 不受 nvm 切换 Node 版本影响;
# npm 版则装在当前 Node 版本的全局目录里, 用 nvm 换 Node 大版本后需要重装。
# ---------------------------------------------------------------------------

# 把某个工具已知的安装目录补进当前 PATH, 并刷新命令缓存
# $1=命令名 $2=候选目录 (可为空)
agent_add_path() {
  local bin_dir="${2:-}"
  if [ -n "$bin_dir" ] && [ -d "$bin_dir" ]; then
    case ":$PATH:" in
      *":$bin_dir:"*) ;;
      *) export PATH="$bin_dir:$PATH" ;;
    esac
  fi
  hash -r 2>/dev/null || true
  command -v "$1" >/dev/null 2>&1
}

# 用官方 curl 脚本安装一个工具; 装完必须能找到命令才算成功
# $1=显示名 $2=命令名 $3=安装脚本 URL $4=执行脚本的 shell (sh|bash) $5=安装目录
install_agent_curl() {
  local name="$1" binary="$2" url="$3" shell_bin="$4" bin_dir="$5"
  if ! command -v curl >/dev/null 2>&1; then
    echo "[warn] curl 不可用, 无法用 curl 方式安装 $name"
    return 1
  fi
  echo "[install] $name (curl: $url)"
  curl -fsSL "$url" | "$shell_bin" || return 1
  if agent_add_path "$binary" "$bin_dir"; then
    return 0
  fi
  echo "[warn] $name 的 curl 安装脚本执行完了, 但找不到命令 $binary (查找过 PATH 和 $bin_dir)"
  return 1
}

# $1=显示名 $2=命令名 $3=npm 包名 $4=method (auto|curl|npm)
# $5=curl URL $6=curl 用的 shell $7=安装目录
install_agent() {
  local name="$1" binary="$2" npm_pkg="$3" method="$4" url="$5" shell_bin="$6" bin_dir="$7"

  # 已装 (不分 curl/npm 哪种方式装的) 就跳过; 先把已知安装目录补进 PATH 再判断,
  # 免得其实装过、只是当前 shell 的 PATH 没带上那个目录而误判未装、重复安装
  if agent_add_path "$binary" "$bin_dir"; then
    echo "[skip] $name already installed: $("$binary" --version 2>/dev/null | head -n 1 || echo "$binary")"
    return 0
  fi

  case "$method" in
    npm)
      echo "[mode] $name: 强制 npm 安装 (--force-npm / method=npm)"
      install_npm_global "$npm_pkg" || return 1
      ;;
    curl)
      install_agent_curl "$name" "$binary" "$url" "$shell_bin" "$bin_dir" || return 1
      ;;
    auto)
      if install_agent_curl "$name" "$binary" "$url" "$shell_bin" "$bin_dir"; then
        :
      else
        echo "[fallback] $name 的 curl 安装失败, 自动回退到 npm 安装"
        install_npm_global "$npm_pkg" || return 1
      fi
      ;;
  esac

  # 验收: 不管哪种方式, 最后必须能找到命令
  if agent_add_path "$binary" "$bin_dir"; then
    echo "[ok] $name: $("$binary" --version 2>/dev/null | head -n 1 || echo '已安装')"
    return 0
  fi
  # npm 报告已装但命令不在 PATH 的情况 (多半是 nvm 没加载到对应 Node 版本), 视为失败并说明
  echo "[warn] $name 安装流程结束但仍找不到命令 $binary, 请检查 PATH / nvm 当前 Node 版本"
  return 1
}

install_codex() {
  install_agent "codex" "codex" "@openai/codex" "$CODEX_METHOD" \
    "https://chatgpt.com/codex/install.sh" "sh" "$HOME/.local/bin"
}

install_opencode() {
  install_agent "opencode" "opencode" "opencode-ai" "$OPENCODE_METHOD" \
    "https://opencode.ai/install" "bash" "$HOME/.opencode/bin"
}

# ---------------------------------------------------------------------------
# 主流程: 系统级在前 (无 sudo 时自动跳过), 用户级始终执行
# 单步失败不中断后续步骤, 最后统一汇报。
# ---------------------------------------------------------------------------
FAILED=()

run_step() {
  local name="$1"; shift
  if "$@"; then
    return 0
  else
    echo "[warn] 步骤失败: $name (继续执行后续步骤)"
    FAILED+=("$name")
    return 0
  fi
}

# 只运行被选中的组件 (含自动补上的依赖); curl 是前置步骤, 不算可选组件,
# 只在有已选组件需要它时才运行
if want "tmux"; then run_step "tmux" install_tmux; fi
if want "jq"; then run_step "jq" install_jq; fi
if [ "$NEED_CURL" -eq 1 ]; then run_step "curl" ensure_curl; fi
if want "docker"; then run_step "docker" install_docker; fi
if want "uv"; then run_step "uv" install_uv; fi
if want "nvm"; then run_step "nvm" install_nvm; fi
if want "node"; then run_step "node" install_node; fi
if want "codex"; then run_step "codex" install_codex; fi
if want "opencode"; then run_step "opencode" install_opencode; fi

echo "------------------------------------------------------------"
echo "[done] 本次计划安装: $RESOLVED_SET"
if [ -n "$NOT_SELECTED_SET" ]; then
  echo "[done] 本次未选择 (未安装): $NOT_SELECTED_SET"
fi
if [ "$HAS_SUDO" -eq 1 ]; then
  echo "[done] 模式: sudo"
else
  echo "[done] 模式: user / 无 sudo"
  _sys_selected=""
  for _c in tmux jq docker; do
    if want "$_c"; then _sys_selected="$(add_unique "$_sys_selected" "$_c")"; fi
  done
  if [ -n "$_sys_selected" ]; then
    echo "       已选的系统级组件 ($_sys_selected) 在无 sudo 时无法用 apt 安装 (已装的除外), 如未装可让管理员有 sudo 时再运行本脚本补装。"
  fi
fi
if [ "${#FAILED[@]}" -gt 0 ]; then
  echo "[done] 以下步骤失败, 请看上面的日志: ${FAILED[*]}"
  exit 1
fi
if want "nvm" || want "node"; then
  echo "[done] 全部完成。注意: 新装的 nvm/node 需要新开一个终端 (或执行 source \"\$HOME/.nvm/nvm.sh\") 才能直接使用。"
else
  echo "[done] 全部完成。"
fi
