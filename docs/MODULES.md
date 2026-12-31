# Building and updating modules

[中文说明](#模块构建与更新) · [Build the desktop](BUILD.md) · [Release checklist](RELEASE.md)

The public preview ships three optional business modules. Use the host and packages from the **same public build**. The original distribution also used version 1.2.0, but its samples and package bytes differ. Do not install preview packages into an existing installation or copy a release ledger into a live workspace.

| Source directory | Module ID | Package in the build |
| --- | --- | --- |
| [Archive](../modules/archive/) | `archive-room` | `packages/档案室.hxwmod` |
| [Messaging](../modules/messaging/) | `exchange` | `packages/交流.hxwmod` |
| [Collaboration](../modules/collaboration/) | `collaboration` | `packages/协作.hxwmod` |

Open **模块管理 → 选择模块包** in the preview. Select one package, check the displayed name and version, then confirm. Repeat for the other modules in any order. The overview shows which modules are enabled. For an update, select a newer compatible package the same way. If its source or version is rejected, keep the existing module and check the matching release.

## Verify without a Windows installation

From the repository root with Python 3.11, run these commands. They require only the standard library and no network access.

```powershell
python -IBu -X utf8 tools/pack_modules.py --check
python -IBu -X utf8 -m unittest discover -s tests -p test_modules.py -v
```

The first command reproduces all three packages in memory and prints the module IDs and SHA-256 digests. The tests also load a staged host in a new process. They check the package contents, retained manuals, incompatible builds and a synthetic version update.

## How packaging works

1. The [packager](../tools/pack_modules.py) reads the exact paths in the host's [format contract](../platform/desktop/business110.py). Each module contains its payload, `manifest.json`, administrator and assistant instructions (`admin.json` and `assistant.json`), and `changes.txt`.
2. The host encoder produces a canonical format-2 ZIP. File order, metadata, line endings and the manual text affect the digest. Preserve checked-in bytes. A generic ZIP tool cannot reliably recreate this encoding.
3. The build checks the entire package and retained guide against [reviewed public digests](../tools/public_modules.json), then reads the package back through the host parser. The build never generates new approvals from unchecked input.
4. The full desktop build invokes `tools/pack_modules.py --dest <stage>` on a fresh copy of `platform/`, before creating the application file manifest. It writes `packages/` and replaces only that copy's `desktop/trust110.py`. If staging fails, start again with a fresh copy. The original ledger in the repository stays untouched.

The digests let developers verify matching bytes against a trusted checkout. They do not independently authenticate a download. Rebuilding does not sign a package or authorize it on another host.

## Reviewing updates

Keep each published pair of module ID and version immutable. Review source, guide and payload changes together. Update the module manifest's per-file SHA-256 values and increment its version. Review the canonical package digest and the digest of the complete guide produced by the encoder. A new reviewed pin uses `version`, `package_sha256` and `guide_sha256`. Move all prior public pins for that module into its optional `history` list in ascending version order, oldest first, with those same three fields per row. This keeps prior package records and manuals readable by a matching new host. A published preview host cannot learn new pins just by receiving a ZIP.

Run the checks above, then exercise install, disable, re-enable, update, uninstall and reinstall in a disposable preview. Keep prior artifacts available for reinstallation. For a release, follow the [release checklist](RELEASE.md). Do not reuse the original distribution's pins or signing material for a preview.

## 模块构建与更新

公开预览版的三个业务模块可以按需安装。请使用同一批公开底座和模块包。原发行版也标为 1.2.0，但两版的演示内容和包摘要不同，不能混装。请保留现有安装，使用全新的预览目录。

1. 在预览版打开「模块管理 → 选择模块包」，从上表的 `packages/` 目录选择一个包，核对模块名和版本后确认。其余模块按需安装，顺序不限。
2. 更新时同样选择新包。若提示来源或版本不符，请保留现有模块并核对发行说明。不要手改已安装底座的信任清单。
3. 仅核对源码时，在仓库根目录用 Python 3.11 执行上面的两条命令。第一条在内存中生成三个包并输出摘要，第二条在临时副本中用新进程测试读取、版本隔离和历史手册保留。无需联网、私钥或用户数据。
4. [完整构建](BUILD.md)会在生成程序文件清单前，将三个包及配套摘要写入全新的暂存副本。源码中的原发行清单保持原样。若文件校验失败，先检查换行、清单与内容是否匹配，勿直接重压目录或关闭校验。

发布后，同一模块编号和版本对应的内容应保持不变。改动代码或说明时，需要提升模块版本号、更新文件清单并独立复核包和手册摘要。在[公开摘要清单](../tools/public_modules.json)中，用 `history` 按版本从旧到新保留该模块过去的公开记录。每项只含 `version`、`package_sha256`、`guide_sha256`。新底座可据此复核旧包和卸载后保留的手册。旧底座不会因为收到新包就自动接受新摘要。

发布前在独立合成环境复验安装、停用、再启用、更新、卸载和重装，留存上版安装包。详见[发布流程](RELEASE.md)。
