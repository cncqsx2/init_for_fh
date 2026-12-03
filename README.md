# init4fh

初始化一台 Debian/Ubuntu 机器的常用工具脚本，外加几个小工具。

## init.sh — 选择性安装

可安装组件（8 个）：

| 组件 | 级别 | 依赖 |
|---|---|---|
| tmux | 系统级，需 sudo (apt) | — |
| jq | 系统级，需 sudo (apt) | — |
| docker | 系统级，需 sudo (apt 官方仓库) | — |
| uv | 用户级 | 需要 curl |
| nvm | 用户级 | 需要 curl |
| node | 用户级 | nvm |
| codex | 用户级 | node+nvm（`--codex-method curl` 时无此依赖） |
| opencode | 用户级 | node+nvm（`--opencode-method curl` 时无此依赖） |

默认不加选择参数时安装全部，与旧版行为一致。只想装某几个时：

```bash
./init.sh                              # 全部
./init.sh --only docker                # 只装 Docker
./init.sh --only codex                 # 只装 Codex（auto 方式会自动补上 nvm + node 作 npm 回退）
./init.sh --only docker,codex          # Docker + Codex
./init.sh docker codex                 # 同上，组件名可直接当参数
./init.sh --only codex --codex-method curl   # 只装 Codex 本体，不装 node/nvm
./init.sh --only system                # 只装 tmux + jq + docker
./init.sh --only user                  # 只装 uv + nvm + node + codex + opencode
./init.sh --skip tmux,opencode         # 全部里去掉这两个
./init.sh --dry-run --only codex       # 只看安装计划，不真正安装
./init.sh --list                       # 列出组件 / 分组 / 依赖
./init.sh --interactive                # 交互输入要装的组件
./init.sh --help                       # 完整用法
```

依赖会被自动补齐：选 `node` 会自动装 `nvm`；选 `codex`/`opencode`（npm 或 auto 方式）会自动装 `nvm + node`。
如果用 `--skip` 显式跳过了必需依赖，脚本会直接报错并给出改法，不会装到一半才失败。

其它原有选项保持不变：`--mode auto|sudo|user`、`--force-npm` / `--force-curl`、
`--tools-method` / `--codex-method` / `--opencode-method`。所有步骤幂等，已装的会跳过。

## 其它文件

- `sshgen.py` — 生成 scp/rsync 传输命令的小工具（保存的密码默认脱敏显示，见 `docs/security-review.md`）
- `export_uv_cache_wheels.py` — 把 uv 缓存里的包重新打包成 wheel
- `tar_with_datetime.sh` — 带时间戳打包
- `docs/ip-purity-check.md` — IP 纯净度查询手册
- `docs/security-review.md` — 本仓库的敏感内容检查结论
- `gitee/` — Gitee git push 排障笔记
