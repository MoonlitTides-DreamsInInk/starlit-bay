# Building and updating modules

[中文说明](#模块构建与更新) · [Build the desktop](BUILD.md) · [Release checklist](RELEASE.md)

The 1.2.1 host includes the desk. All four independently versioned 1.4.0 packages start enabled. Use **Manage modules** to remove, disable, reinstall or update them individually. Use matching packages from this public build. Other editions have separate ledgers.

| Source directory | Module ID | Manifest scope | Package in the build |
| --- | --- | --- | --- |
| [Archive](../modules/archive/) | `archive-room` | `archive` | `packages/档案室.hxwmod` |
| [Messaging](../modules/messaging/) | `exchange` | `talk` | `packages/交流.hxwmod` |
| [Collaboration](../modules/collaboration/) | `collaboration` | `work` | `packages/协作.hxwmod` |
| [Memory](../modules/memory/) | `memory` | `memory` | `packages/记忆库.hxwmod` |

To reinstall a removed module, open **Manage modules → Choose package**, select the corresponding package and check the name and version before confirming.

### Archive and Memory

Archive gives you access to saved conversations and documents. The history import interface is limited to the synthetic demo. A separately installed library blocks it. Memory manages notes, tasks, preferences and their revisions. Memory uses the existing personal archive permission. Enabling it alone does not grant access to original sources. To inspect an original conversation, enable Archive as well and check the viewer's permissions.

The owner sets **Memory → Member memory → Correction settings → Require assistant approval for memory changes**. The default is off for new public stores and on for existing stores without an explicit setting. When off, only the owner can directly correct another member's active memory. A correction keeps the prior version and reason. Other authorized reviewers can only suggest changes.

The public 1.4.0 ledger retains the 1.2.0 and 1.3.0 package and guide digests for the first three modules. Those older Archive packages included Memory. If Memory has never been managed separately, an enabled older Archive can still provide it. Once you explicitly manage Memory, disabling or removing it prevents that fallback. Install the separate Memory package before updating an older Archive to 1.4.0 if you need continuity. Removing either module leaves the stored records intact.

## Verify without a Windows installation

From the repository root with Python 3.11, run these commands. They require only the standard library and no network access.

```powershell
python -IBu -X utf8 tools/pack_modules.py --check
python -IBu -X utf8 -m unittest discover -s tests -p 'test_modules*.py' -v
```

The first command reproduces all four packages in memory and prints the module IDs and SHA-256 digests. Tests use a staged host in a fresh process to verify package contents and retained manuals. Synthetic fixtures cover earlier package layouts, version updates and the independent Archive and Memory switches.

## Language resources

Each business package from 1.3 onward includes a UTF-8 file at `locales/en.json`. The keys are the original Chinese interface labels, and values are English plain text. For instance, the following file keeps the counter placeholder.

```json
{"查看":"View","共 {count} 项":"{count} items"}
```

Keep placeholder names and counts. Each dictionary may contain up to 2,500 unique keys and occupy up to 192 KiB. Each key and value can contain up to 1,200 characters. Do not include HTML, scripts, control characters, secrets or personal data. The whole business package still has a 1 MiB limit.

The desktop verifies the package and every file digest before it registers the dictionary under the module ID. Only enabled modules have live dictionaries. Updating or rolling back the module changes its dictionary with the package. Disabling or uninstalling a module removes its active translations. Missing translations and compatible 1.2 packages fall back to the Chinese source. Retained manual history keeps its original wording. Never use a translated label as a database key, permission or command.

Data-only tools using format 1 can supply an optional `en` dictionary to [the packer](../platform/desktop/hxwmod104.py). It adds `locales/en.json` to the same manifest, with a 48 KiB file limit within the existing 256 KiB total. Use a subset of that tool's original name, summary, changes, title, steps, notes, label, hint and button strings. The desktop filters translations to the visible fields for each role. Tool translations have no effect on platform controls or neighboring modules. Omit `en` to keep the original encoding.

## How packaging works

1. The [packager](../tools/pack_modules.py) reads the exact paths in the host's [format contract](../platform/desktop/business110.py). Each module contains its payload, `manifest.json`, administrator and assistant instructions (`admin.json` and `assistant.json`), and `changes.txt`.
2. The host encoder produces a canonical format-2 ZIP. File order, metadata, line endings and the manual text affect the digest. Preserve checked-in bytes. A generic ZIP tool cannot reliably recreate this encoding.
3. The build checks the entire package and retained guide against [reviewed public digests](../tools/public_modules.json), then reads the package back through the host parser. The build never generates new approvals from unchecked input.
4. The full desktop build invokes `tools/pack_modules.py --dest <stage>` on a fresh copy of `platform/`, before creating the application file manifest. It writes `packages/` and replaces only that copy's `desktop/trust110.py`. If staging fails, start again with a fresh copy. The original ledger in the repository stays untouched.

The digests let developers verify matching bytes against a trusted checkout. They do not independently authenticate a download. Rebuilding does not sign a package or authorize it on another host.

## Reviewing updates

While preparing **unpublished 1.4.0 drafts only**, a maintainer can run `python -IBu -X utf8 tools/pack_modules.py --prepare-140` in an independent source copy. Repeat after changes to draft files. This rewrites the four candidate manifests and the public pin file while retaining the 1.2.0 and 1.3.0 public pins. Inspect the changes before using the verification commands above. Builds, tests and CI never refresh the source pins. Once the versions have been published, use new version numbers for further changes.

Keep each published pair of module ID and version immutable. Review source, guide and payload changes together. Update the module manifest's per-file SHA-256 values and increment its version. Review the canonical package digest and the digest of the complete guide produced by the encoder. A new reviewed pin uses `version`, `package_sha256` and `guide_sha256`. Move all prior public pins for that module into its optional `history` list in ascending version order, oldest first, with those same three fields per row. This keeps prior package records and manuals readable by a matching new host. A published preview host cannot learn new pins just by receiving a ZIP.

Run the checks above, then exercise install, disable, re-enable, update, uninstall and reinstall in a disposable preview. Keep prior artifacts available for reinstallation. For a release, follow the [release checklist](RELEASE.md). Do not reuse the original distribution's pins or signing material for a preview.

## 模块构建与更新

1.2.1 底座自带书桌，四个 1.4.0 模块默认启用。可在「模块管理」单独停用、卸载、重装或更新。请使用同批公开版的底座和模块包。

1. 重装时，在「模块管理 → 选择模块包」选择对应的 `.hxwmod`，核对模块名和版本后确认。
2. 更新时同样选择新包。若提示来源或版本不符，请保留现有模块并核对发行说明。不要手改已安装底座的信任清单。
3. 仅核对源码时，在仓库根目录用 Python 3.11 执行上面的两条命令。第一条在内存中生成四个包并输出摘要，第二条在临时副本中验证读取、版本隔离和历史手册保留，并用合成包测试旧布局及档案室与记忆库的独立开关。无需联网、私钥或用户数据。
4. [完整构建](BUILD.md)会在生成程序文件清单前，将四个包及配套摘要写入全新的暂存副本。源码中的原发行清单保持原样。若文件校验失败，先检查换行、清单与内容是否匹配，勿直接重压目录或关闭校验。

### 档案室与记忆库

档案室用于查阅已保存的对话与资料。历史导入仅限合成体验，独立安装的库会拒绝这类请求。记忆库用于管理笔记、待办、偏好和修订历史。记忆库沿用个人档案权限，可以单独启用。若需查阅原始对话，还要启用档案室并核对查阅权限。

所有者可在「记忆库 → 成员记忆 → 纠正设置」管理「修改记忆需要助手确认」。开源版新建库默认关闭，旧库未明确设置时默认开启。关闭后，只有所有者可直接纠正其他成员的有效记忆，修订会保留旧版本和依据。其他获准查阅的管理员仍只能提出建议。

1.2.1 公开底座保留前三个模块在 1.2.0 和 1.3.0 公开版的整包摘要和手册摘要。旧版档案室包含记忆功能。若从未单独管理记忆库，启用旧版档案室时仍可使用其中的记忆功能。单独管理记忆库后，停用或卸载它会持续生效，旧版档案室不会再代为启用。如需不中断记忆功能，请先安装记忆库，再把旧版档案室更新到 1.4.0。卸载模块会保留已保存的记录。

### 语言包随模块生效

自 1.3 起，业务包内的 `locales/en.json` 使用 UTF-8，中文界面原文为键，英文纯文本为值。插值名称与数量保持一致，例如 `{count}`。词典不超过 192 KiB、2,500 条，键和值各不超过 1,200 字符。不得放入标记、脚本、控制字符、凭证或个人资料。业务包总上限仍为 1 MiB。

底座核对整包及文件摘要后，按模块编号分别读取语言包。模块启用时自动注册，更新与回退时跟随当前版本，停用和卸载后不再提供译文。旧版无语言包或译文缺失时显示原文。保留的手册历史、用户原话和业务记录不因语言切换而重写。

格式 1 的轻量工具可向打包函数传入可选的 `en` 字典。打包后同样使用 `locales/en.json`，上限 48 KiB，工具包总上限仍为 256 KiB。只能翻译工具自身名称、摘要、变更、操作字段及对应角色的手册内容。返回的译文随查看权限过滤，不能代替底座提示，也不会改变其他模块。省略 `en` 可保留原编码。

仅在 **1.4.0 未发布草稿** 的独立副本里，维护者可运行 `python -IBu -X utf8 tools/pack_modules.py --prepare-140`，重建四个业务包的候选清单与公开摘要，并保留 1.2.0 和 1.3.0 的公开记录。草稿改动后可重复运行。请先独立复核变化，再执行上述检查。常规构建、测试和 CI 不会刷新源码中的摘要。

发布后，同一模块编号和版本对应的内容应保持不变。改动代码或说明时，需要提升模块版本号、更新文件清单并独立复核包和手册摘要。在[公开摘要清单](../tools/public_modules.json)中，用 `history` 按版本从旧到新保留该模块过去的公开记录。每项只含 `version`、`package_sha256`、`guide_sha256`。新底座可据此复核旧包和卸载后保留的手册。旧底座不会因为收到新包就自动接受新摘要。

发布前在独立合成环境复验安装、停用、再启用、更新、卸载和重装，留存上版安装包。详见[发布流程](RELEASE.md)。
