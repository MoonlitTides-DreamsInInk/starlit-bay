# Local release checklist · 发布与更新

[Build](BUILD.md) · [Tests](TESTING.md) · [Modules](MODULES.md) · [Connectors](CONNECTORS.md) · [Changes](../CHANGELOG.md)

## Produce a local candidate

The working identifier is `1.2.1`. The filenames below identify the expected local output. Publication requires a separate review.

From a clean public source tree on Windows x64, run one of the following commands. The second uses a previously prepared cache and runs the extra desktop tests on a private Windows desktop. Choose an unused output folder. Use a short writable local TEMP for tests.

```powershell
python -IBu -X utf8 tools/release.py --out artifacts
```

```powershell
python -IBu -X utf8 tools/release.py --out preview --cache .cache/packages --offline --with-desktop
```

This command only writes local files. It inspects an explicit source list, exports and reads back the source ZIP, runs the source tests in that copy, compiles the Windows build, and verifies the extracted binaries, independent modules and client ZIPs. It tests new installations with synthetic data, backup read-back, repair, and cross-module persistence. A failing step keeps the candidate out of the final output folder. Windows desktop interaction is a separate check, required before a maintainer publishes a desktop build. It needs a signed-in Windows session. Never run these checks against an existing installation.

| File | Audience |
| --- | --- |
| StarlitBay-1.2.1-windows-x64.zip | Demo and independent Windows installation, including all four module files |
| StarlitBay-1.2.1-source.zip | Corresponding source, tools, tests and documentation |
| StarlitBay-1.2.1-modules.zip | Archive, Memory, Messaging and Collaboration packages for the matching public platform |
| Bay-codex-1.2.0.zip, Bay-dsh-1.2.0.zip, Bay-sdk-1.2.0.zip | Optional clients and SDK, distributed separately |
| SHA256SUMS.txt | SHA-256 digest of every ZIP in this batch |

The connector version remains 1.2.0. Compare source and generated tool catalogs with the [v1.2.0-oss.1 clients](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/tree/v1.2.0-oss.1/connectors). Reuse a published filename only when the ZIP digest matches. If the bytes differ, stop and resolve versioning before publication. Module versions follow their own reviewed manifests.

## Review before uploading

1. Review the changes and release notes. Preserve the historical v1.2.0 and v1.2.0-oss.1 tags. Use a distinct public preview identifier for this batch. A tag must point to the reviewed source commit.
2. Review every new path in tools/platform-files.txt and tools/source-files.txt. Inspect generated files for unintended content, personal information, system paths and credentials. Include licenses, corresponding source and dependency notices. Do not include a database, private signing file, backup or local app profile.
3. Keep the main branch checks green on both Linux and Windows. The [workflow](../.github/workflows/check.yml) has read-only repository permissions. It does not publish, sign or deploy. Do the native Windows test separately. Report skips and limitations.
4. Create a draft prerelease only after approval. Attach the same six ZIPs and SHA256SUMS.txt. Recheck the downloaded bytes and the extracted demo. Change download instructions only when the assets are accessible. If an asset is wrong, withdraw the bad download and publish a new revision. Preserve prior tags and the last known-good package.

### First-run review

- Use [the verification block](INSTALL.md#sha-256) on the six-entry checksum list and Windows ZIP. Recheck with a synthetic mismatch. The block must stop before extracting anything.
- Follow [the first launch guide](START-HERE.md) on a blank demo. Verify both languages, installation of missing modules, an individual module install, the optional North Shore example, reopening Quick start and a normal tray exit. Confirm that the example is unavailable in a separate installation.
- Confirm release notes state the Windows signing status and point to [the SmartScreen guidance](INSTALL.md#english). Keep screenshot captions tied to the desktop version they show. This preview uses desktop 1.2.1, four modules at 1.4.0 and the original 1.2.0 connector downloads.

## Compatible updates

Use only synthetic data to check the [update path](INSTALL.md#updates). Open the desk with no modules. Test Memory on its own and with Archive. Confirm that stopping Archive blocks access to originals while preserving note history. Restore Archive and check the same source. Test older module packages and the new version separately. For a compatible upgrade, enable Memory before replacing the older combined Archive. Verify that disabling or removing Memory keeps it off even when an older Archive remains active. Keep the results for direct corrections, suggestions and permission checks in the release evidence. [Review checklist](TESTING.md#memory)

Keep platform, module and client versions distinct. For a new public host release, review the version checks in the installer and native entry points before raising the version. Test the supported previous public install, retain a verified backup and check rollback on disposable data. Only repair or update an installation registered for this distribution. The original private edition has a different ledger and registration.

For each changed module, review its manifest, guide and file hashes, increment the module version and retain the hashes of older public packages as described in [MODULES.md](MODULES.md). A new digest needs a compatible host ledger or a separately authorized release signature. Never silently replace a released package at the same version. Publish a compatibility note for updated connectors. New account permissions require an owner's separate approval.

## 中文发布流程

- 只从审核过的干净源码构建。使用上方第二条命令可在离线缓存下同时复验原生桌面。脚本从指定文件清单打出源码包，再从源码包独立编译，在另一份解压副本中核验安装、建库、登录、备份读回、修复、模块和业务数据。通过后才写入指定的全新目录。
- 上表列出六份 ZIP 和同批校验单。客户端可以单独下载。对照旧包核对连接器源码、动态生成的工具清单和整包摘要。字节有变化时先停止发布，明确版本和命名后再继续。底座、四个模块和连接器各自维护版本，新的模块校验值须由对应的底座认可。旧包与手册记录保留，跨发行系列禁止覆盖更新。
- 本地组包、GitHub 持续集成和上传发布分开进行。工作流没有写入仓库的权限。桌面版发布前还须实机检查界面。未经批准不创建远端标签、不上传资产。保留原 v1.2.0 和 v1.2.0-oss.1 标签，为预览包采用独立标识。
- 按[安装说明](INSTALL.md#sha-256)核对六包清单和 Windows ZIP，另用合成错值验证中止。按[首次使用指南](START-HERE.md)复核中英文、首次默认启用、单装模块、可选示例、重开引导与停服。独立安装不得写入示例。在发布说明注明 Windows 签名状态及 SmartScreen 指引。底座为 1.2.1，四个模块为 1.4.0，客户端沿用 1.2.0。
- 仅在隔离环境用合成资料[核对升级](INSTALL.md#updates)，包括空底座、单装记忆库、档案室停用与恢复、旧模块包兼容、原个人权限、纠正开关、新旧版本与通知。按[记忆权限清单](TESTING.md#memory)逐项记录结果。
- 维护者应复核版本说明、文件清单、凭证和隐私排查、对应源码及授权。发布后从公开页面下载并逐包复核。发现问题时先撤下有问题的下载，保留上一批可用版本，修复后新建发布记录。请勿把正式库、聊天、环境配置、签名私钥或独立备份当作发布附件。
