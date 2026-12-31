# Testing Starlit Bay

[中文说明](#测试说明) · [Build](BUILD.md) · [Release checklist](RELEASE.md)

Run commands from the repository root using Python 3.11. The business examples use invented members, a map and a route correction. No model credentials, personal conversations or databases are required. The Windows tests open local services on loopback.

## Source tests

```powershell
python -IBu -X utf8 -m unittest discover -s tests -v
```

To run only the portable business tests, use the command below. These tests use the Python standard library and run without a Windows installation or network access.

```powershell
python -IBu -X utf8 -m unittest discover -s tests -p test_business.py -v
```

| Test | What it checks |
| --- | --- |
| [Business rules](../tests/test_business.py) | The actual message and task dispatchers handle quoted replies, read-only observation, group join boundaries, duplicate sends, same-title projects, task revisions and independent review. A read-only memory fixture exercises the review filters and audit rules. |
| [Module packaging](../tests/test_modules.py) | The public module builder packages the reviewed files, verifies the packaged code and guides, and rejects changed or inconsistent inputs. See [Module builds](MODULES.md). |
| [Connectors](../tests/test_clients.py) | The packager checks client ZIP contents and unbound configuration templates. In-memory clients exercise private-only memory access, expiry and receipt checks after a timeout. |
| [Distribution checks](../tests/test_distribution.py) | Check archive names and file bytes, pinned service files and offline dependency integrity. |

## Check a Windows build

Use a **fresh, trusted** copy of the complete application. These checks run code from it. Keep any existing installations, app data and backups separate. Use a writable local NTFS volume and a short, ordinary `TEMP` directory outside the distribution. If you already launched the app in this copy, build or extract another one.

```powershell
$dist = (Resolve-Path -LiteralPath '.\dist\StarlitBay-1.2.0').Path
python -IBu -X utf8 tools/verify_dist.py $dist
python -IBu -X utf8 tests/smoke_install.py --dist $dist
python -IBu -X utf8 tests/smoke_desktop.py --dist $dist
```

The [installer check](../tests/smoke_install.py) uses both supported fresh install layouts in a temporary directory. It tests first sign-in, portable backup verification, repair, rejection of an unrelated edition and withdrawal of an unused installation. It skips Windows startup registration.

The [business integration check](../tests/smoke_desktop.py) copies the package into a disposable directory, runs the bundled Python runtime and creates a fresh synthetic store. It installs all three modules and uses the same service calls as the desktop. Only the test setup inserts a built-in synthetic transcript through the verified archive package. It exercises the following workflows.

1. Locate the exact quoted line. Check the owner's read-only view and another member's access before a grant, after a grant and after revocation.
2. Propose a correction. Only the member can accept it. The original version remains available.
3. Send a message, check its receipt, create a task, submit a delivery and review it. Archive an independent note after approval.
4. Shut down and reopen the store. Confirm the correction, message, project progress, note and revoked access persisted.

For the [native window check](../tests/native_smoke.py), use a signed-in, interactive Windows x64 session with Microsoft Edge WebView2 Runtime installed.

```powershell
python -IBu -X utf8 tests/native_smoke.py --dist $dist
```

This separate check starts the application twice on a private desktop. It checks the WebView2 workbench, close-to-tray behavior, restoration, normal shutdown and reuse of the synthetic account. Both checks remove their temporary copies on normal completion. A failure returns a nonzero exit code. Report only the failing stage and redacted error. Never attach a private store, recovery code or session transcript.

Passing these checks covers local synthetic workflows. It does not establish compatibility with a live assistant client or verify autonomous model responses.

## 测试说明

从仓库根目录执行上方命令。源码业务测试只需要 Python 3.11 标准库。消息和任务直接调用模块实现，成员记忆查阅使用内存中的只读样本。第一条命令还会核验三个模块包、连接器包、未绑定的配置模板和超时回执。要核对档案的真实存储、权限和重开效果，请继续运行 Windows 成品测试。

- **准备成品**　使用可信、完整、尚未启动过的构建或解压目录。`TEMP` 应指向成品目录以外的本机可写 NTFS 短路径。已有安装、私人资料和备份无需参与。
- **安装与修复**　运行 `smoke_install.py`，核对独立数据目录、首次登录、跨机备份在本机读回、拒绝不同来源的安装、缺件修复和撤回空安装。
- **业务联调**　`smoke_desktop.py` 用成品内置运行环境在临时副本里创建合成库，安装三个模块，核对原话、授权与撤销、记忆修订、消息回执、任务交付复核和归档。停服重开后再读回。测试专用的虚构原话从已核验的档案室模块写入，不读取任何聊天窗口。
- **桌面验证**　`native_smoke.py` 需要已登录的 Windows x64 图形会话与 WebView2 Runtime。在独立桌面核对工作台、收起到托盘、恢复、正常停服和再次启动。
- **判断结果**　检查每条命令的退出码，成功应为 0。遇到异常请只提供失败阶段和已脱敏的错误类型。三项成品测试正常完成后都会清理临时副本。

测试只使用合成数据，服务仅在本机回环地址运行。通过后仍需另外核对日常客户端接入和真实模型自主回复。
