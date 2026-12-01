# 第三方组件与许可

本项目（职称评审 PDF 打码工具）以 **GNU Affero General Public License v3.0 or later（AGPL-3.0-or-later）** 发布，
完整条款见仓库根目录的 [LICENSE](LICENSE)。

之所以选择 AGPL 而不是 MIT，核心原因是**打码引擎依赖 MuPDF**，而 MuPDF 采用 AGPL-3.0（或 Artifex 商业许可）。
本项目通过 PyMuPDF 调用 MuPDF，属于 AGPL 意义上的结合作品，随包分发二进制时必须整体遵守 AGPL。

> 想要在闭源商业产品中使用本项目，需要先向 Artifex 购买 MuPDF/PyMuPDF 商业许可，
> 届时本项目亦可另行提供宽松许可（dual licensing）——见文末「商用授权」。

## 随包分发的组件

下表是打包产物（`dist/职称评审PDF打码工具.app` 或 `dist/PDFRedactor/`）里实际包含的第三方二进制，
以及对应的许可义务。macOS 产物中的位置以 `Contents/Frameworks/` 为例。

| 组件 | 版本 | 许可证 | 产物中的位置 | 我们的义务 |
| --- | --- | --- | --- | --- |
| MuPDF（经由 PyMuPDF） | 1.28.x / PyMuPDF 2.2 | **AGPL-3.0** | `libmupdf.dylib`、`libmupdfcpp.so`、`pymupdf/_mupdf.so` | 以 AGPL 开放全部对应源码（本仓库即源码）；附许可全文 |
| PySide6（Qt for Python） | 6.12 | **LGPL-3.0-only**（本项目选用该分支） | `QtCore`、`QtGui`、`QtSvg`、`QtNetwork`、`PySide6/`、`shiboken6/` | 动态链接、允许用户替换 Qt 库；附许可全文；提供 Qt 源码获取方式 |
| Python 运行时 | 3.15 | PSF License | `Python`、`Python.framework` | 附许可全文 |
| Pillow | 13.x | MIT-CMU | 仅构建期脚本（`tools/`），不进入运行时 | 无 |
| openpyxl / 等测试依赖 | — | 各自许可 | 不进入产物 | 无 |

### MuPDF / PyMuPDF（AGPL-3.0）

- 版权：Copyright © Artifex Software, Inc.
- 许可全文：<https://www.gnu.org/licenses/agpl-3.0.html>（本仓库 [LICENSE](LICENSE) 即该文本）
- 对应源码：<https://github.com/NineFox1988/pdf-redactor>（本项目全部源码）
- MuPDF 源码：<https://github.com/ArtifexSoftware/mupdf>
- 商业许可：<https://artifex.com/licensing/>

按 AGPL-3.0 第 6 条，任何收到本程序二进制的人都有权获得对应源码；本仓库公开托管全部源码，即满足该义务。
若你分发了修改后的版本，同样需要向接收者提供你自己的修改源码。

### Qt / PySide6（LGPL-3.0）

- 版权：Copyright © The Qt Company Ltd.、Python Software Foundation 等
- 许可全文：<https://www.gnu.org/licenses/lgpl-3.0.html>
- Qt 源码：<https://download.qt.io/official_releases/QtForPython/>、<https://code.qt.io/>
- 遵守方式：本项目**动态链接** Qt 共享库（`Contents/Frameworks/` 下为独立的 `.framework`/`.dylib`），
  未做静态链接、未修改 Qt 源码；终端用户可自行替换这些库文件以使用修改过的 Qt 版本。
  如果你重新分发本程序的二进制，请同时保留 Qt 的 LGPL 许可文本与本说明。

### Python（PSF License）

- 许可全文：<https://docs.python.org/3/license.html>
- 遵守方式：打包产物中保留 `Contents/Resources/`（或 Windows 下的 `python3*.dll` 与 `LICENSE.txt`）自带许可文件。

## 本项目自身

```
Copyright (c) 2026 NineFox1988

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU Affero General Public License as published
by the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU Affero General Public License for more details.

You should have received a copy of the GNU Affero General Public License
along with this program.  If not, see <https://www.gnu.org/licenses/>.
```

## 商用授权（Dual Licensing）

如果你希望在**闭源**产品中集成本项目或其代码，或需要免除 AGPL 第 13 条（网络交互）义务，
请：

1. 向 **Artifex Software** 购买 MuPDF / PyMuPDF 商业许可（<https://artifex.com/licensing/>）；
2. 取得该许可后联系本项目作者，就本项目代码另行商定宽松（MIT/Apache-2.0）许可。

未取得 MuPDF 商业许可之前，本项目只能以 AGPL-3.0 使用，**不能**以 MIT 或任何其他宽松条款再分发。
