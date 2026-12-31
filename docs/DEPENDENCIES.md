# 构建依赖 · Build dependencies

**面向开发者。** Windows x64 体验包随附程序专用的 Python，普通用户不需要另装 Python 或执行这里的命令。桌面窗口需要本机可用的 .NET Framework 4.8 和 [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/)。下面的工具准备构建材料，不安装系统组件。

**For developers.** The Windows x64 preview ships its own Python interpreter. End users need .NET Framework 4.8 and the [WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/) on Windows. The staging tool only prepares application files and does not install those system components.

## 在线准备，离线复用 · Prepare once, build offline

从仓库根目录运行。构建机使用 Python 3.11，以下示例全部使用标准库。选一个新的暂存目录，缓存单独存放。第一次只下载和校验，不启动工作台。

Run in the repository root with Python 3.11. Use a new staging directory and a separate cache. The first command populates the cache without starting the app.

```powershell
python.exe -IBu -X utf8 tools/dependencies.py --fetch-only --cache ../bay-cache
python.exe -IBu -X utf8 tools/dependencies.py --cache ../bay-cache --offline --dest ../bay-stage
python.exe -IBu -X utf8 tools/dependencies.py --verify --dest ../bay-stage
```

- 可将整个缓存目录复制到离线构建机。第二行可单独运行，移除 `--offline` 后会下载缺件。第三行直接检查已展开的文件，无需缓存或网络。
- 工具只创建 `lib/`、`core/app/runtime/` 和 `core/app/vendor/`。目标中任一目录已存在时会拒绝覆盖。不要指向已安装的程序或数据目录。
- 如果缓存的文件长度或 SHA-256 不符，检查来源并换一个空缓存重试。校验失败时不要把出错文件的散列写回锁文件。
- Copy the whole cache to another build machine if needed. Without `--offline`, staging will fetch missing archives. `--verify` checks the extracted files locally without needing the cache.
- The tool refuses existing dependency directories. Do not target a live installation or data folder. If verification fails, investigate the source and try a fresh cache.

## 材料和随包说明 · Sources and notices

[锁文件](../tools/dependencies.lock.json)列出每个上游压缩包的 HTTPS 地址、字节数、SHA-256 和最终文件树摘要。[构建工具](../tools/dependencies.py)按清单读取压缩包，不运行 pip、NuGet 安装脚本或第三方构建钩子。各依赖的许可文件随对应组件保留。

The [lock file](../tools/dependencies.lock.json) records each HTTPS URL, size and SHA-256, plus a digest of the staged tree. The [tool](../tools/dependencies.py) reads the archives directly. Third-party notices stay with their components.

| 上游组件 · Component | 固定版本 · Version | 随包文件 · Notice location |
| --- | --- | --- |
| [CPython x64 embeddable](https://www.python.org/downloads/release/python-3119/) | 3.11.9 | `core/app/runtime/LICENSE.txt` |
| [Microsoft.Web.WebView2 SDK](https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.3405.78) | 1.0.3405.78 | `lib/LICENSE.txt`, `lib/NOTICE.txt` |
| [cryptography](https://pypi.org/project/cryptography/50.0.2/) | 50.0.2 | `cryptography-50.0.2.dist-info/licenses/` |
| [cffi](https://pypi.org/project/cffi/2.1.1/) | 2.1.1 | `cffi-2.1.1.dist-info/licenses/LICENSE` |
| [pycparser](https://pypi.org/project/pycparser/3.12/) | 3.12 | `pycparser-3.12.dist-info/licenses/LICENSE` |
| [typing_extensions](https://pypi.org/project/typing-extensions/4.16.0/) | 4.16.0 | `typing_extensions-4.16.0.dist-info/licenses/LICENSE` |
| [shamir-mnemonic](https://pypi.org/project/shamir-mnemonic/0.3.0/) | 0.3.0 | `core/app/vendor/shamir_mnemonic-0.3.0.dist-info/LICENSE` |

表中单独列出的 `*.dist-info` 路径位于 `core/app/runtime/Lib/site-packages/`。CPython 保留上游的标准库 ZIP，扩展放入 `DLLs/`，通过 `python311._pth` 限定搜索目录。WebView2 只提取 .NET Framework 的 Core、WinForms 和 x64 Loader 及说明文件。

The four unqualified `*.dist-info` paths are relative to `core/app/runtime/Lib/site-packages/`. CPython keeps the upstream standard library ZIP. The tool places extension modules in `DLLs/` and pins the import paths in `python311._pth`. WebView2 contributes the .NET Framework Core and WinForms assemblies, x64 Loader and notices.

## 维护锁文件 · Updating the lock

版本固定用于复现这次构建。维护者更新依赖时应复核来源、兼容性、许可文件和上游摘要，再独立核对生成目录。留意服务端对 `cryptography` 的版本检查。重跑离线构建、工作台启动和合成数据测试后再发布。

Pinning makes this build reproducible. Before changing pins, review upstream metadata, compatibility and notices. The service also checks the `cryptography` version. Repeat the offline build, app startup and synthetic tests before release.

`tree_sha256` 使用按相对路径排序的 UTF-8 清单计算。每一行为小写 SHA-256、两个空格、使用正斜杠的相对路径和换行符 LF。它只覆盖上述三个依赖目录。

The tree digest covers only the three dependency directories. Hash the UTF-8 manifest sorted by relative path, with one line per file containing its lowercase SHA-256, two spaces, the slash-separated relative path and LF.
