# Changelog · 更新记录

## 1.2.0 open-source preview · 开源预览

The preview prepares the existing desktop application for building, testing, and packaging from public source. It introduces no new business features. Check [Releases](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/releases) for available builds.

- The platform, three modules, and connector sources now live under [platform](platform/), [modules](modules/), and [connectors](connectors/).
- [Build instructions](docs/BUILD.md) explain how to prepare the Windows x64 desktop. The Windows package has separate entry points for the synthetic demo and a fresh installation.
- [Module packaging](docs/MODULES.md) and [client packaging](docs/CONNECTORS.md) describe the independent packages. Keep preview packages separate from existing installations and other distribution channels.
- [Synthetic tests](docs/TESTING.md), [release checks](docs/RELEASE.md), bilingual READMEs, [contribution guidance](CONTRIBUTING.md), and [security reporting](SECURITY.md) support public review.

本次开源预览保留 1.2.0 的业务功能，整理底座、三个初始模块及连接器源码，补齐构建、独立测试、制包及反馈指引。可用的下载包以发布页为准。Windows x64 包可从解压目录进入合成体验，或在全新目录试装。请使用同一发行系列的配套包。

## v1.2.0 · Original source snapshot

The [original v1.2.0 tag](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/tree/v1.2.0) contains the desktop platform, the Archive, Messaging, and Collaboration modules, and the Chinese user manual. It predates the current packaging tools. Subsequent documentation added the MPL-2.0 and artwork notices, the North Shore map example, and seven screenshots from the synthetic demo.

[最初的源码快照](https://github.com/MoonlitTides-DreamsInInk/starlit-bay/tree/v1.2.0)包含底座、档案室、交流、协作和中文使用手册。MPL-2.0 及品牌美术说明、手绘地图示例与七张合成体验截图随后加入主分支。当前构建步骤适用于开源预览源码。
