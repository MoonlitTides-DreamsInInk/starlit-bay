# Contributing to Starlit Bay

[简体中文](#参与贡献) · [README](README.md) · [Build](docs/BUILD.md) · [Tests](docs/TESTING.md)

A useful first contribution can be a reproducible bug report, a corrected instruction, or a small regression test. The desktop UI is in Chinese. Reports and pull requests are welcome in English or Chinese.

## Report a problem

1. Check the [changelog](CHANGELOG.md) and existing [issues](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/issues) for a matching report. For an access-control issue, data exposure, or another security concern, follow [SECURITY.md](SECURITY.md).
2. Reproduce the problem in a fresh directory with synthetic accounts and invented notes. Specify the commit or package name, Windows version, launch mode, and affected module. For a build issue include your Python version and the failing step.
3. Open an [issue](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/issues/new/choose). Explain what you expected and what happened. A small example is enough, such as saving a test to-do and finding it twice on the desk.

Public reports must omit real conversations, private memory, user data, account and device IDs, full logs, configuration files, local paths, backups, recovery codes, keys, and credentials. Recreate examples with invented values.

## Prepare a change

- Start from the current source on `main` and create a branch for one change. The historical `v1.2.0` snapshot predates this build layout.
- Keep shared interfaces in [the platform](platform/). Access another module through its published interface. Preserve the boundaries between personal notes and shared project records.
- For a module change, follow [the packaging guide](docs/MODULES.md) to check the package, manifest, and both bundled help files. See [the connector guide](docs/CONNECTORS.md) for client changes.
- Keep examples synthetic. Use a disposable directory, never a personal installation. A contribution should not require another contributor’s login, private signing key, real chat, or a paid model call.

Run the tests from the repository root using Python 3.11.

```powershell
python -IBu -X utf8 -m unittest discover -s tests -v
```

For a build or desktop change, follow [BUILD.md](docs/BUILD.md) and [TESTING.md](docs/TESTING.md). For documentation, check relative links and images and keep the English and Chinese introductions aligned. See [RELEASE.md](docs/RELEASE.md) for how to check a candidate package.

## Submit a pull request

Explain the user-visible effect, affected modules, exact checks run, and pending verification. Distinguish synthetic responses from model runs. Review the diff for generated files, credentials, private configuration, and data. Keep the existing license notices and follow the [brand and artwork terms](BRAND.md).

## 参与贡献

欢迎用中文或英文反馈。可以从一条可复现的问题、一处文档修正或一项回归测试开始。

1. 查看[更新记录](CHANGELOG.md)和[已有问题](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/issues)。涉及越权、信息泄露等问题时，改按[安全反馈](SECURITY.md)处理。
2. 用全新目录、合成账号和虚构资料复现。通过[问题入口](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/issues/new/choose)说明版本或提交、Windows 版本、合成体验或独立安装、相关模块、操作步骤、预期和实际结果。构建问题再说明 Python 版本和失败步骤。
3. 从最新 `main` 新建分支，每次聚焦一项改动。保留个人记忆与共享内容的权限边界，跨模块操作通过底座接口完成。修改模块时核对[模块包和两份内置手册](docs/MODULES.md)，修改客户端时核对[连接器说明](docs/CONNECTORS.md)。
4. 在仓库根目录用 Python 3.11 运行上方测试命令。桌面和构建变更另按[构建说明](docs/BUILD.md)与[测试说明](docs/TESTING.md)验证。修改文档时检查中英文入口、链接和图片。
5. 提交合并请求时，写清影响、测试命令、结果和未验证事项。明确区分合成回包与真实推理。保留许可声明，并遵守[品牌与美术说明](BRAND.md)。

请勿上传真实聊天、私人记忆、用户数据、账号或设备编号、完整日志、配置、本机路径、备份、恢复码、密钥和凭证。提交前检查文件差异，移除构建产物和个人内容。
