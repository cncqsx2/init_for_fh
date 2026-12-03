# 导出 uv 缓存 wheel：缺少 `wheel` 命令

`export_uv_cache_wheels.py` 会扫描 uv 缓存里已解包的发行版，再用 `wheel pack` 打成 `.whl`。脚本本身不自带打包能力，必须能调用到可用的 `wheel` 命令。

## 现象

在已激活的项目 venv 下直接跑脚本：

```bash
python3 ../init_for_fh/export_uv_cache_wheels.py
```

输出类似：

```text
Cache: /root/.cache/uv
Distributions found: 23
error: Could not find a working wheel command. Install wheel or pass --wheel-command explicitly. Tried: /workspace/http-passthrough-proxy/.venv/bin/python3 -m wheel
```

缓存扫描已经成功（找到 23 个发行版），失败发生在真正打包之前。

## 原因

脚本按下面顺序找打包命令（见 `resolve_wheel_command()`）：

1. 若传了 `--wheel-command`，只用这一条
2. 否则若传了 `--python`，试 `<python> -m wheel`
3. 否则试当前解释器 `sys.executable -m wheel`，再试 PATH 上的 `wheel`

当前会话用的是 `http-passthrough-proxy/.venv` 的 Python。这个 venv 里有 FastAPI、httpx、pytest 等业务依赖，没有安装 `wheel` 包，PATH 上也没有独立的 `wheel` 可执行文件，所以探测失败。

`wheel` 不是 Python 标准库。`python3 -m wheel` 能跑，前提是当前解释器已经 `pip install wheel`。

## 解决

给正在使用的那个 Python 安装 `wheel`，再重跑脚本。

```bash
# 装到当前 venv（与报错里 Tried: 那条解释器一致）
/workspace/http-passthrough-proxy/.venv/bin/python3 -m pip install wheel

# 确认模块可用
/workspace/http-passthrough-proxy/.venv/bin/python3 -m wheel version

# 再导出
/workspace/http-passthrough-proxy/.venv/bin/python3 \
  /workspace/init_for_fh/export_uv_cache_wheels.py
```

本次实际结果：`wheel==0.48.0` 安装成功，23 个发行版全部导出，`failed=0`。默认输出目录是当前工作目录下的 `wheelhouse/`。

若当时 cwd 是 `http-passthrough-proxy/`，wheels 会落在：

```text
/workspace/http-passthrough-proxy/wheelhouse/
```

可用 `-o` 改输出目录：

```bash
python3 /workspace/init_for_fh/export_uv_cache_wheels.py -o /path/to/wheelhouse
```

## 其它做法

不往当前 venv 装包时，显式指定已经带 `wheel` 的解释器或命令：

```bash
# 系统 / 其它环境里的 Python
python3 ../init_for_fh/export_uv_cache_wheels.py --python /usr/bin/python3

# 直接指定 wheel 可执行文件或完整命令
python3 ../init_for_fh/export_uv_cache_wheels.py --wheel-command wheel
python3 ../init_for_fh/export_uv_cache_wheels.py --wheel-command "/usr/bin/python3 -m wheel"
```

`--python` 在同时传 `--wheel-command` 时会被忽略。

只想确认缓存里有哪些包、先不打包：

```bash
python3 ../init_for_fh/export_uv_cache_wheels.py --dry-run
```

`--dry-run` 只列发行版，不探测 `wheel` 命令。

## 排查顺序

1. 看报错里的 `Tried:`，确认脚本实际用的是哪个 Python
2. 对该解释器执行 `python -m wheel version`；失败就 `python -m pip install wheel`
3. 或改用 `--python` / `--wheel-command` 指向已有 `wheel` 的环境
4. 需要时加 `--overwrite` 覆盖已存在的同名 `.whl`

写库或打包单包失败时，脚本会继续处理其余发行版，并在输出目录写下 `wheel-export-failures.txt`。本次 23 个全部成功，没有生成失败报告。
