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
| [Module languages](../tests/test_modules_locales.py) | Check matching module versions, enablement, tool permissions, placeholders and invalid language resources. |
| [Distribution checks](../tests/test_distribution.py) | Check archive names and file bytes, pinned service files and offline dependency integrity. |

## Check a Windows build

Use a **fresh, trusted** copy of the complete application. These checks run code from it. Keep any existing installations, app data and backups separate. Use a writable local NTFS volume and a short, ordinary `TEMP` directory outside the distribution. If you already launched the app in this copy, build or extract another one.

```powershell
$dist = (Resolve-Path -LiteralPath '.\dist\StarlitBay-1.2.5').Path
python -IBu -X utf8 tools/verify_dist.py $dist
python -IBu -X utf8 tests/smoke_install.py --dist $dist
python -IBu -X utf8 tests/smoke_onboard121.py --dist $dist
python -IBu -X utf8 tests/smoke_start130.py --dist $dist --invitations
python -IBu -X utf8 tests/smoke_setup121.py --dist $dist
python -IBu -X utf8 tests/smoke_desktop.py --dist $dist
python -IBu -X utf8 tests/smoke_example130.py --dist $dist
```

For the [upgrade test](../tests/smoke_upgrade140.py), supply the original public Windows ZIP from v1.2.1 or v1.2.0-oss.1. It validates the archive digest, preserves synthetic account and module records through an update, and restores a verified backup to a fresh installation.

```powershell
python -IBu -X utf8 tests/smoke_upgrade140.py --dist $dist --previous $previousZip
```

The [installer check](../tests/smoke_install.py) uses both supported fresh install layouts in a temporary directory. It tests first sign-in, portable backup verification, repair, rejection of an unrelated edition and withdrawal of an unused installation. It skips Windows startup registration.

The [business integration check](../tests/smoke_desktop.py) copies the package into a disposable directory, runs the bundled Python runtime and creates a fresh synthetic store. It installs all four modules and uses the same service calls as the desktop. The test setup loads the verified Archive and Memory payloads to seed a fictional transcript in the isolated store. It exercises the following workflows.

1. Locate the exact quoted line. Check the owner's read-only view and another member's access before a grant, after a grant and after revocation.
2. Propose a correction. Only the member can accept it. The original version remains available.
3. Send a message, check its receipt and create a task with criteria. Return the first delivery for correction and review the second one. Archive an independent note after approval.
4. Shut down and reopen the store. Confirm the correction, message, project progress, note and revoked access persisted.

The [optional sample check](../tests/smoke_example130.py) verifies both languages, the archived quote and its group reply, project progress, duplicate protection and resumption after an interrupted attempt. It also checks rejection for ineligible users, installed stores and occupied demos.

For the [native window check](../tests/native_smoke.py), use a signed-in, interactive Windows x64 session with Microsoft Edge WebView2 Runtime installed.

```powershell
python -IBu -X utf8 tests/native_smoke.py --dist $dist
python -IBu -X utf8 tests/smoke_start130.py --dist $dist
```

The [first-run UI test](../tests/smoke_start130.py) compiles the matching WinForms sources with a [test-only driver](../tests/Start130.cs) in a temporary folder. It opens a clean WebView2 demo for **Try demo** and a separate one for custom setup and restart. It follows a quoted message, protects drafts and checks that the module manager stays open without showing an empty catalog during reloads. Use `--shots <new-folder>` for local screenshots. The driver is excluded from the Windows distribution. Use the native window check above to exercise the unmodified executable.

The native window check starts the application twice on a private desktop. It checks the WebView2 workbench, close-to-tray behavior, restoration, normal shutdown and reuse of the synthetic account. The Windows checks remove their temporary copies on normal completion. A failure returns a nonzero exit code. Report only the failing stage and redacted error. Never attach a private store, recovery code or session transcript.

Passing these checks covers local synthetic workflows. It does not establish compatibility with a live assistant client or verify autonomous model responses.

## First launch review

Use isolated copies of a verified build. These checks can be performed without signing into any assistant or changing a personal profile. For a downloadable ZIP, use [the checksum comparison](INSTALL.md#sha-256) on that release's original archive. On a separate test copy, also try a missing or duplicate checksum entry and a changed archive. Every failure should stop the check.

| Scenario | Expected result |
| --- | --- |
| In a fresh demo select **Try demo** twice quickly | The desk opens automatically with four enabled modules and one sample project. The shortcut is gone when the guide reopens. |
| Create a task with three criteria, submit it as a second member, then return it with two boxes checked | The return requires a reason and keeps a separate result for each criterion. The assignee can see what to fix. |
| Resubmit and reopen the approval form | All boxes start clear. Approving with two of three checked is blocked. After all three pass, reloading shows both deliveries and both decisions. A legacy task with no list still follows its original workflow. |
| Open a new demo and choose Open desk | All four modules are already enabled. No sample data appears. Reopen Quick start from Manage modules. |
| Invite a synthetic assistant and approve it locally | Compare the local check code before approval. Verify the generated name, separate workspace and ten device checks. A verified sign-in must leave native wake, native sessions and reasoning untested. |
| Disable Messaging and uninstall Memory, then repair and reopen | Both choices persist. No sample records appear. The original account and workspace mapping are retained. |
| Enable the modules, then disable and re-enable one | The language resources follow the active version. Other modules retain their own labels. The saved contents of records stay unchanged. |
| In separate blank demo copies, create the sample once in each language | Look for **Sample · North Shore map** or **示例 · 北岸地图**. The fourth line contains “dashed gold line” or “金色虚线”. The project has two tasks and one passed review. Reopen the demo and check that no duplicate records appeared. |
| Try adding the example to a demo containing fictional user records or to a separately installed store | Existing records remain unchanged. The example is unavailable. |

## Memory

This is a manual review checklist for the 1.2.5 release. Use disposable stores and fictional accounts only. Record which cases you actually ran, the platform and module versions, expected and observed results, and any skips.

| Test | Expected result |
| --- | --- |
| Skip setup in a fresh demo, then install just Memory | The lakeside desk opens both times. Personal notes and revision history work with Memory alone. |
| In a separate demo with all four modules, add the map sample. Disable Archive, then re-enable it. | Saved memory and history remain available. The original chat is unavailable while Archive is off. Enabling it restores lookup subject to permission. |
| Check a new public store and an upgraded store with no saved choice | In **Member memory → Correction settings**, the new store starts with approval off and the older store requires approval. Reopening preserves an explicit choice. |
| With approval off, use the owner to correct a member’s fictional note | Check the original version, new version, reason, correction history and notice to the member. The original chat stays unchanged. |
| Require approval and attempt the same workflow | The owner can suggest a correction. Only a member’s acceptance or revision changes the note. Rejecting a suggestion leaves it untouched. |
| Grant review access for one member to a second administrator | In either mode this administrator can suggest changes only. No access to unrelated members or unapproved original chats is granted. Revoke access and check again. |
| Enable an approved older Archive that includes memory support. Then separately install Memory. | Confirm continuity before updating Archive. Disable or remove Memory. The older Archive must respect this choice across restarts. |
| Reuse an approved test account and compatible older modules | Existing permissions stay the same. Check that adding Memory requires no new account and gives an unapproved client no personal access. |

## 测试说明

从仓库根目录执行上方命令。源码业务测试只需要 Python 3.11 标准库。消息和任务直接调用模块实现，成员记忆查阅使用内存中的只读样本。第一条命令还会核验四个模块包、连接器包、未绑定的配置模板和超时回执。要核对档案的真实存储、权限和重开效果，请继续运行 Windows 成品测试。

- **准备成品**　使用可信、完整、尚未启动过的构建或解压目录。`TEMP` 应指向成品目录以外的本机可写 NTFS 短路径。已有安装、私人资料和备份无需参与。
- **安装与修复**　运行 `smoke_install.py`，核对独立数据目录、首次登录、跨机备份在本机读回、拒绝不同来源的安装、缺件修复和撤回空安装。
- **跨版升级**　将 `$previousZip` 设为 v1.2.1 或 v1.2.0-oss.1 的原版 Windows 压缩包，运行 `smoke_upgrade140.py`，核对合成记录、旧库确认选项、模块与恢复后的版本记录。
- **业务联调**　`smoke_desktop.py` 用成品内置运行环境在临时副本里创建合成库，安装四个模块，核对原话、授权与撤销、记忆修订、消息回执、任务交付复核和归档。停服重开后再读回。测试程序载入已核验的档案室和记忆库后，在隔离库写入虚构原话，不读取任何聊天窗口。
- **桌面验证**　`native_smoke.py` 需要已登录的 Windows x64 图形会话与 WebView2 Runtime。在独立桌面核对工作台、收起到托盘、恢复、正常停服和再次启动。
- **向导交互**　`smoke_start130.py` 将同版界面源码与测试驱动编入临时程序，在独立桌面里分别验证一键体验与默认安装，核对语言切换、跳过和重开、原话与引用、草稿保护、装卸期间的面板及逐次复验历史。可加 `--shots <新目录>` 保存合成截图。交付程序不带测试驱动，直接启动原版 EXE 的检查另由 `native_smoke.py` 执行。
- **示例联调**　`smoke_example130.py` 检查中英文示例、归档原话、带引用的群聊回复、复核进度、重复保护与中断续接。普通成员、单机库和已有自填资料的体验库不能加入示例。
- **记忆与权限**　按[上表](#memory)用独立合成库逐项核对。先看空底座、单独安装记忆库和档案室停用后的查阅差异。再对照公开新库、未设置过的旧库和已明确选择的库。分别核对所有者直接纠正、需助手确认、其他管理员只能建议，以及版本、依据、通知、原始对话和账号权限。写明实测与跳过项。
- **首次体验**　按[首次体验清单](#first-launch-review)在两个隔离副本分别打开空白书桌和示例。核对四个模块默认启用，重开后不重复添加示例。
- **安装位置与入驻**　用 smoke_setup121.py 验证安装向导。smoke_onboard121.py 用五个合成账号验证临时 MCP、越权拒绝、生成草稿、重开、自检、修复与单台撤权。仅在临时测试库内自动审批。smoke_start130.py --invitations 和 --invitations en 分别检查中英文精简邀请、核对窗自动关闭及十项能力显示。
- **下载核验**　按[安装说明](INSTALL.md#sha-256)执行只读检查。仅在另备的合成副本上制造清单缺项、重复项和 ZIP 变更，结果应为中止。
- **判断结果**　检查每条命令的退出码，成功应为 0。遇到异常请只提供失败阶段和已脱敏的错误类型。成品测试正常完成后会清理临时副本。

测试只使用合成数据，服务仅在本机回环地址运行。通过后仍需另外核对日常客户端接入和真实模型自主回复。

## Delivery checks · 主动收件验证

Run `python -IBu -X utf8 -m unittest discover -s tests -p test_delivery.py` to check per-device consent, scope, expiry, pause, revocation, notification handling and rollback targets without a host.

For a separate host test, use two new synthetic accounts and isolated profiles. Check that neither can receive content before opt-in. Permit just one device first. After enabling both devices, send a long direct message, restart each host and confirm the next turn uses the same room. Test a group mention and a project separately. Record only the outcome, receipt count and whether the session was reused. Report whether the host used fixed local responses or a real model.

本机隔离验证使用合成身份与固定回包。复验时先核对未授权设备无法接收正文，再分别核对双向私聊、重开复用、群聊点名、项目交付与复核。区分收到消息、宿主确认、明确回复和自主判断。公开源码中的单元测试不启动日常客户端，也不验证真实模型。

## 1.2.5 history coverage · 对话导入覆盖范围

See [tested behavior and limitations](VALIDATION.md). Run the test discovery command above with `-v` to see individual cases. Native device and storage tests require Windows. Compressed fixture tests require the exact optional zstd DLL accepted by the application. Those cases report a skip when the dependency is unavailable. The local Windows release run includes that decoder.

在临时工作区用合成索引核对主会话、侧聊、重名、日期筛选、改名和去重。核对隐私筛选、越权与暂停，确认停止跟随后新改名不再生效。Windows 专用用例和依赖指定解码库的用例在环境不符时显示跳过。复跑时请区分通过和跳过。
