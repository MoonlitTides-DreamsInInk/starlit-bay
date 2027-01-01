# Starlit Bay 1.2.5 · What was tested / 幻星湾 1.2.5 验证记录

[English](#evidence) · [中文](#中文说明) · [Run the public tests](TESTING.md) · [Release files](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/releases/tag/v1.2.5)

## Evidence

The local Windows run passed 133 tests. The release number identifies the software. The evidence below distinguishes the public build, separate local deployments and work that still needs live testing. The release contains no user conversation, model account, private device profile or installed database.

| Environment | Observed result | Scope |
| --- | --- | --- |
| Public Windows build, fresh local directories | Built from the source package. Verified default installation of four modules, English and Chinese first-run screens, demo, tray restore, stopping the service, repair and package checks. | Windows x64. The executable has no Authenticode signature. Read the [installation notes](INSTALL.md#english) before running it. |
| Public 1.2.1 → 1.2.5, fictional library | Updated the prior public ZIP, checked account IDs, module records and the correction preference, exported a portable backup, verified it and restored it into a separate installation. | [Reproduction script](../tests/smoke_upgrade140.py). Keep the original installation and a verified backup. |
| Installed public build, generated Codex history | Selected one workspace, verified two main conversations and one side chat, held a flagged group, traced a day and a quote, reread the original body, retried without duplicates, followed a title change and an append, then stopped and verified the next rename was ignored. | Local integration exercise with a fictional index and logs. The public [test suite](../tests/) also checks dates, scope, provider formats and repeated imports. |
| Isolated DSH and Codex exercises | Fixed local responses tested routing, conversation reuse and recovery. DSH v4 logs from a disposable client exercised import and new messages. | No live model calls in release testing. No DSH branch reconstruction. The external host installations are not included. |
| Messaging, collaboration and memory | Fictional accounts exercised message receipts, assignment, delivery, partial checklist review, return reasons, resubmission and approval. Verified member access controls and correction history. | Tests of application behavior. The North Shore conversation is [prewritten](../platform/desktop/example130.py). |

### Earlier local use

In a separate installation a live Codex model replied twice in one private conversation. The follow-up used the prior result and both replies reached Starlit Bay. A separate attempt with the desktop conversation open produced an answer but required manual intervention on the return path. The two successful replies did not establish uninterrupted live delivery. A previous installation also imported selected real Codex history once. A local 1.2.4 → 1.2.5 update retained accounts and settings, with backups verified before and after.

These observations are specific to that configured installation. A complete project negotiated, executed and reviewed autonomously by live Codex and DSH assistants is **still unverified**. Live automatic collection of personal conversations was not part of the public release checks. A user must separately connect a host, grant access, configure its model and account for its usage.

## History import

Uncompressed history works without an additional decoder. Compressed records require the exact [verified Git for Windows zstd runtime](../platform/desktop/codex_zstd.py). When it is absent or differs, compressed history cannot be imported. Leave the original files intact.

1. Back up the installed library. The owner selects **Memory → Member memory → Original conversations**. Check the member, approved device, Archive and Memory modules, personal archive grant and [source registration](../connectors/插件开发指南.md#对话导入).
2. Choose the workspace root as opened in the client. The list uses an index. Previewing selected conversations reads those logs. Recently changing groups are deferred for 15 minutes. Review held groups and remove anything you do not wish to archive. Screening may miss sensitive information.
3. Confirm the selection. By default this is a one-time import of visible messages and timestamps. System instructions, tool output and attachments are excluded. Cancel to interrupt. Hiding the progress window keeps processing in the background. A retry skips identical verified segments.
4. Optional following checks the selected sessions about every 15 seconds. New sessions and new side chats require a separate selection. Title-only mode skips message bodies. Stop following, lock or exit to end collection. Signing in again does not restart it.
5. Filter by last activity in the list or by message date after preview. Dates select whole conversations. Use the day picker inside a conversation to jump to its first matching message with surrounding context intact.

## 中文说明

### 本次公开版使用合成数据验证的内容

本机 Windows 共通过 133 项自动化测试。下列安装、界面与升级验证另外执行。

- **安装与恢复**　在 Windows x64 从源码包构建，检查中英文引导、默认四模块、示例、托盘收起与恢复、停服和安装修复。用公开版 1.2.1 的原始安装包升级，核对账号编号、模块和纠正设置，用迁移备份在另一套空白安装中重建。
- **对话与采集**　在独立安装中使用虚构的 Codex 索引和日志。导入两个主会话和一个侧聊，一组触发筛选的记录暂缓。核对日期、原文、成员隔离和重试去重，再确认改名、新增发言和停止跟随。DSH 的隔离验证覆盖 v4 独立会话和新增发言，暂不还原分支。
- **交流与协作**　隔离宿主使用本机固定回包验证会话路由、续接和恢复。合成任务验证了签收、分工、交付、逐项核对、退回原因、重新交付和复验。另核对了成员查阅边界和纠正记录。北岸地图对话是预写示例。
- **使用范围**　Windows 程序未做系统代码签名，请先[核对来源和摘要](INSTALL.md#sha-256)。本次发行检查未调用真实模型，发布包不含个人对话、账号凭证或原安装数据库。

**压缩日志的限制**　普通文本日志无需额外解码库。压缩日志依赖与[内置校验值](../platform/desktop/codex_zstd.py)匹配的 Git for Windows 解码库。缺少该库或版本不匹配时，压缩内容不能导入。请保留原文件。

### 之前在单独配置的本机环境中验证过的内容

- **真实私聊**　Codex 真实模型在同一私聊完成两轮回复，第二轮沿用上一轮的结果，两条均回到幻星湾。另一次开着桌面会话的测试生成了答案，回传时需要人工处理。长期无人值守的可靠性仍待验证。
- **历史导入与本机升级**　曾一次性导入选定的真实 Codex 历史会话。本机安装从 1.2.4 升至 1.2.5，原有账号和设置保留，升级前后均核验备份。两个发行系列请分开维护。
- **仍待实测**　公开版开箱后的真实模型接入、日常个人会话持续采集，以及 Codex 与 DSH 两个真实助手自主协商、执行、交付和复核的完整任务。宿主账号、模型权限和用量需另行安排。

### 找回旧版本

[提交历史](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/commits/main/)可以按提交查看当时的源码。[旧版下载](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/releases)保留已发布的程序和校验单。Git 只记录提交到仓库里的文件。旧程序无法替代个人备份，请从已核验的备份恢复资料。

See [commit history](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/commits/main/) for source snapshots and [releases](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/releases) for packaged versions. Personal data requires a separate verified backup.
