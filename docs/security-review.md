# 敏感内容检查

检查日期：2026-11-05
范围：当前工作区全部文件 + 全部 git 历史（`git rev-list --all` 的所有 blob）

## 结论：没有发现已泄露的真实敏感信息

逐项核对结果：

| 检查项 | 结果 |
|---|---|
| 私钥（`BEGIN ... PRIVATE KEY`、id_rsa 内容等） | 无。只有 `~/.ssh/id_rsa`、`~/.ssh/id_rsa.pub` 这类**路径提及**（在 `gitee/` 排障笔记里），没有密钥内容 |
| API Key / Token（GitHub `ghp_`/`github_pat_`、OpenAI `sk-`、AWS `AKIA` 等模式） | 无。`docs/ip-purity-check.md` 里出现的都是占位符 `YOUR_API_KEY` |
| 真实密码 | 无。代码里没有硬编码密码 |
| 真实 IP / 手机号 / 邮箱 | 无。文档里的 IP 都是示例：`1.1.1.1`、`127.0.0.2`、`8.8.8.8`。git 提交作者是 Gitee 的 noreply 地址 `17517147+a136z15@user.noreply.gitee.com`，仓库名里的 `a136z15` 本身就是公开的仓库所有者 |
| `.env` / `*.pem` / `*.key` 等敏感文件被提交 | 无，且 `.gitignore` 已覆盖 `.env`、`.env.*`、`.sshgen.conf`、`*.pem`、`*.key` |
| `gitee/*.docx` 二进制内容 | 已解开检查正文与文档属性，与同目录 `.md` 内容一致，无额外敏感信息 |

## 发现的设计层风险（不是泄露，是代码处理敏感信息的方式）

### 1. `sshgen.py` 保存并打印明文 SSH 密码 —— 本次已修

原问题：

- 密码明文存放在 `~/.sshgen.conf`（有 `chmod 600`，且已被 `.gitignore` 排除，不会进仓库）；
- `sshgen.py show` 会把明文密码直接打印到终端（滚动记录、截图、日志都可能留痕）；
- 生成的命令用 `sshpass -p <密码>`，密码会出现在进程参数里（`ps` 可见），且密码未经引用，含空格/引号等特殊字符时会拼坏命令。

本次修改：

- `show` 默认只显示 `******** (saved, N chars)`，需显式 `show --reveal` 才打印明文，并附带警告；
- 生成命令改用 `SSHPASS='...' sshpass -e ...`，密码不再出现在进程参数里，并用 `shlex.quote` 引用；
- 文件头注明：该配置文件和生成的命令本身仍含明文密码，能用 SSH 密钥登录时优先用密钥。

遗留本质限制：这个工具的目的就是生成带密码的传输命令，所以复制出来的命令里必然有明文密码——粘贴到哪里，就要把哪里当敏感信息对待。

### 2. `init.sh` 用 `curl | sh` / `curl | bash` 安装 —— 已知模式，未改

uv、nvm、codex、opencode、Docker GPG key 都走官方地址的远程脚本/文件下载，这是这些工具官方推荐的安装方式，但本质上是信任对应域名当时的内容。介意时可改用 `--force-npm` 安装 codex/opencode，或先手动下载脚本检查后再执行。

### 3. `docs/ip-purity-check.md` —— 无问题

示例命令中的 Key 均为 `YOUR_API_KEY` 占位符；文档末尾本身也提醒了对外贴结果前遮掉真实 IP。

## 复查方法

```bash
# 工作区
grep -RInE --exclude-dir=.git '(BEGIN .*PRIVATE KEY|ghp_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})' .
# 全部历史里被跟踪的文件名
git ls-files | grep -iE '\.env|\.pem|\.key|id_rsa|credential|secret'
```
