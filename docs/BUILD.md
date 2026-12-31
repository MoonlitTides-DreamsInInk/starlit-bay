# Build the Windows preview · 构建开源预览版

[简体中文](#中文构建步骤) · [Try the app](INSTALL.md) · [Dependencies](DEPENDENCIES.md) · [Testing](TESTING.md) · [Release checklist](RELEASE.md)

## What you need

Use Windows x64, Python 3.11 x64, Windows PowerShell 5.1 and .NET Framework 4.8 with the built-in 64-bit C# compiler. To open the desktop, install [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/) if it is missing. The SDK files used for compilation come from the dependency lock. The application UI is Chinese.

Use the source ZIP from the **same preview** or a clean checkout containing this file. The historical v1.2.0 tag does not include these build tools. Keep the repository on a short local writable path, on a fixed NTFS drive other than the reserved S drive. Keep the original bytes of platform/ and modules/. Some of those bytes are checked against manifests. Quoting a path handles spaces. Avoid junctions and synced folders.

## From a clean checkout

Run these commands in PowerShell at the repository root. They require no Python packages on the build machine beyond the Python standard library. The default build downloads seven files from Python.org, PyPI and NuGet. It does not install them into the system.

```powershell
python -IBu -X utf8 tools/check_source.py
python -IBu -X utf8 -m unittest discover -s tests -v
python -IBu -X utf8 tools/build.py
python -IBu -X utf8 tools/verify_dist.py dist/StarlitBay-1.2.0
```

Stop if any command exits with a nonzero code. On success, start the demo with the following command.

```powershell
& ".\dist\StarlitBay-1.2.0\幻星湾.exe"
```

The base starts with an empty module catalog. Install from the packages folder via **模块管理 → 选择模块包**. See [first launch](START-HERE.md). No pre-existing library, personal profile, release signing key or model is used. The test data in the screenshots does not come with the app.

## Offline build

```powershell
python -IBu -X utf8 tools/dependencies.py --fetch-only --cache .cache/packages
python -IBu -X utf8 tools/build.py --offline --cache .cache/packages --dest dist/second-build
```

A missing or changed dependency stops the offline build. If a download fails, verify your network and the lock file before retrying. Never substitute a DLL from an existing installation. Use a new destination each time. The build will not overwrite a folder or create a new manifest for your installation. If your machine blocks local PowerShell scripts, follow your own environment's approval process. The builder does not change execution policy.

## Build inputs

- [build.py](../tools/build.py) copies only reviewed paths from [platform-files.txt](../tools/platform-files.txt). It checks the service pins before compiling. Review changes to the worker list and its manager together. A mismatch stops the build.
- [Modules](MODULES.md) come from the expanded source for each module. The build verifies their payloads and stores a separate **public** module ledger in the staged desktop.
- [Connectors](CONNECTORS.md) use unbound templates. The local interpreter generates the protocol catalogs. No connector is installed into Codex or DSH.
- The builder compiles the desktop, verifies the bundled runtime, creates the package inventory and reads it back. Module hashes and dependency pins are exact. C# compiler timestamps and Windows build tools may change executable bytes between builds.
- A release check runs again from the exported source, verifies the extracted app and runs the installation and module tests. See [release process](RELEASE.md).

## 中文构建步骤

1. 准备 Windows x64、Python 3.11 64 位、Windows PowerShell 5.1、.NET Framework 4.8 与自带的 64 位 C# 编译器。打开桌面还需要 WebView2 Runtime。普通使用者可以直接查看[安装说明](INSTALL.md)。
2. 用同一批次的源码包或包含本说明的仓库检出版本。旧标签 v1.2.0 没有配套构建工具。解压到本机固定盘上的短路径，保留源码原始换行。不要放到现有工作台目录里。
3. 在仓库根目录执行上方第一组四条命令。每条都应正常结束。首次构建从官方来源获取七项依赖，校验文件摘要后组装独立运行环境。无须配置助手、模型、正式库或发布私钥。
4. 成品位于 dist/StarlitBay-1.2.0。先核验，再双击「幻星湾.exe」体验。通过「模块管理 → 选择模块包」从 packages 安装任意模块。
5. 想离线复建时，先按上方离线命令准备缓存，再加 --offline 使用新目标目录。已有目录不会被覆盖。依赖缺失或校验失败时请检查下载来源和缓存，不能从其他安装目录拼凑。
6. [测试说明](TESTING.md)区分源码测试、安装测试、业务联调和原生桌面检查。[发布说明](RELEASE.md)列出组包、更新和回退要求。源码构建不会上传文件、修改系统启动项或连接现有客户端。
