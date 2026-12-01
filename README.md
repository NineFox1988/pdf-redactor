# 职称评审 PDF 打码工具

给 PDF 里的身份证号、手机号、银行卡、病历号、姓名、地址这类信息**真正涂掉**的桌面工具。
支持 Windows、macOS、Linux，全程在本机运行，文件不出门。

> 与「贴一块黑色图片」的区别：本工具用 PDF 标准的 redaction 流程删除字形本身，
> 处理完再用 PyMuPDF 重新提取文本，任何 PDF 阅读器复制、搜索、另存为纯文本都拿不到原文。

## 它能做什么

- **真删除而不是盖色块**：删除文字字形、内嵌图片像素、可点击链接、隐藏文字层、表单域对象，并清除 XMP/文档属性。
- **手动选区**：在预览里拖动鼠标框一块，或直接单击文字把它选中（按词/号整段拾取），
  与智能检测的命中**叠加**生效；选区按页记录，翻页不丢，可撤销、清空本页、清空全部；
  也能反过来单击红色命中框，把某处智能检测结果取消掉（变灰，再点恢复）。
- **批量处理**：拖入一堆 PDF 或整个文件夹（可递归），队列后台跑，随时可停。
- **自定义规则**：正则或固定文本、提取分组、忽略大小写、二次校验（身份证校验位 / 银行卡 Luhn / 邮箱 / 手机号号段）、三种遮盖样式、保留末位、块外扩。
- **扫描件 OCR**：没有文字层的图片型 PDF，可先用本机 Tesseract 识别再打码。
- **打码后自检**：重开成品再扫一遍，报告还有没有残留。
- **命令行**：`pdf-redactor-cli` 可放进脚本或定时任务。

## 三种遮盖样式

| 样式 | 效果 | 适合 |
| --- | --- | --- |
| 黑色块 | 实心涂黑 | 最常用，观感干净 |
| 白色块 | 留白 | 浅色版式、打印省墨 |
| 标签文字 | 在位置写「[已隐去]」 | 公文、需要说明此处已处理 |

标签样式会按格子宽度自动选字号；格子窄到写不下整句时退成 `***`，保证不换行、不压字。

## 右侧两页：智能检测 / 手动选区

- **智能检测**：勾选要用的规则，预览里用红框标出每一处命中，「命中」列给出条数。
- **手动选区**：打开「在预览中选区」后，预览里出现十字光标——
  - **拖框**：按住左键拉一个矩形，松手即选中；
  - **点选文字**：轻点一下（拖动距离小于 4 像素），自动按词/号把整段文字选中
    （`张伟`、`13812345678`、`zhang.wei@example.com`、`2024-04-15`、`ZY20240415001` 都能一次点中）；
  - 选区用琥珀色虚线框标出，与红框（规则命中）区分；「本页 N 处 · 全文 M 处」实时计数。
- **两套命中是叠加的**：切到手动选区不会让规则失效，规则命中照常列出、照常计数，
  「打码当前文件」会把**规则命中 + 手动选区**一起处理，底部的「开始打码」对全部文件同理。
- **取消某处规则命中**：在选区模式下单击红色命中框，它就变灰、不再打码（再单击恢复）；
  「清空本页 / 清空全部」会把手动选区和被取消的命中一起复位。

## 内置规则（21 条，默认开 18 条）

| 规则 | 默认 | 说明 |
| --- | --- | --- |
| 身份证号 | 开 | 按 GB 11643 校验位验证，误报几乎为零 |
| 手机号 | 开 | 中国大陆 11 位，含号段校验 |
| 银行卡号 | 开 | 13～19 位，允许空格/短横分隔，Luhn 校验 |
| 电子邮箱 | 开 | 常规邮箱 |
| 中文姓名（标签引导） | 开 | 「姓名：张伟」「申报人：张伟」这类带标签的，避免全文误伤 |
| 中文地址（标签引导） | 开 | 同上，抓「住址：…」后面的内容 |
| 医疗编号（标签引导） | 开 | 住院号、病历号、门诊号、检验号等 |
| 英文姓名（标签引导） | 开 | Name: / Beneficiary: 后的大写开头姓名 |
| 工号（标签引导） | 开 | 工号、职工号、教工号、教师工号、员工号、人事编号 |
| 单位（标签引导） | 开 | 工作单位、所在单位、申报单位、单位名称 |
| 科室（标签引导） | 开 | 科室、所在部门、教研室、教研组、系部 |
| 证书编号（标签引导） | 开 | 教师资格证号、职称证书号、资格证书号、执业证号 |
| 日期（标签引导） | 开 | 出生日期、入职日期、评审日期、申报日期、填表日期、毕业时间 |
| 申报职称（标签引导） | 开 | 申报职称、申报级别、拟聘岗位、任职资格、申报学科 |
| 评审编号（标签引导） | 开 | 评审编号、申报编号、受理编号、材料编号 |
| 业绩成果（标签引导） | 开 | 业绩成果、主要业绩、科研成果、教学成果（抓到行尾） |
| 论文题目（标签引导） | 开 | 论文题目、代表作、著作名称、教材名称（抓到行尾） |
| IPv4 地址 | 开 | 只匹配 0～255 的合法区段，可带端口 |
| 护照号 | 关 | 两位字母加 7 位数字与工号（JS2018034）撞车，默认关 |
| 自定义敏感词 | 关 | 一行一个词，按字面量匹配 |
| 微信号 | 关 | 短账号容易误伤正文，需要时手动开 |

「职称评审」这一组全是**标签引导**：只有出现「工号：」「论文题目：」这类标签才抓后面的值，
所以「参评教师共 42 人，均按期提交材料」这种正文不会被误伤。同一行出现两个标签时，
取值会在下一个标签前停住（「所在科室：外科学教研室          现任职称：副教授」只抓前者）。
要抓没有标签的字段，用「自定义敏感词」或手动选区。

规则可复制、调整、排序、导入导出（JSON），改动即时生效。

## 装好就能用

### 直接跑源码

```bash
cd pdf-redactor
python3 -m venv .venv
.venv/bin/pip install -e .            # Windows：.venv\Scripts\pip install -e .
.venv/bin/python -m pdf_redactor      # 打开界面
```

也可以把 PDF 直接拖到窗口上，或：

```bash
.venv/bin/python -m pdf_redactor 报告.pdf 附件目录
```

### 打包成独立程序

```bash
.venv/bin/pip install -e ".[dev]"
.venv/bin/python scripts/build.py
```

- macOS 得到 `dist/职称评审PDF打码工具.app`（约 130 MB，含 Qt 与 MuPDF 运行库），拖进「应用程序」即可。
- Windows 得到 `dist\PDFRedactor\职称评审PDF打码工具.exe`，整个目录一起分发。
- Linux 得到 `dist/PDFRedactor/PDFRedactor`，整个目录打包成 tar.gz。

三个平台都要在各自平台上打包；PyInstaller 不支持交叉编译。

打包入口是根目录的 `launcher.py`（不是 `pdf_redactor/__main__.py`）——后者用的是相对导入，
被 PyInstaller 当成脚本执行时会失败。

如果打包时报 `PermissionError: .../Application Support/pyinstaller` 或
`TimeoutError: [Errno 60]`，是系统不让写缓存或磁盘极慢，指定一个可写缓存目录即可：

```bash
PYINSTALLER_CONFIG_DIR=/tmp/pyi-cache python scripts/build.py
```

产物自带全部依赖，目标机器不需要装 Python。

### 扫描件 OCR（可选）

需要本机装有 Tesseract：

```bash
# macOS
brew install tesseract tesseract-lang
# Ubuntu / Debian
sudo apt install tesseract-ocr tesseract-ocr-chi-sim
# Windows：装 UB-Mannheim 版，并把安装目录加入 PATH
```

界面上勾「扫描件 OCR」后，缺文字层的页面会先识别再打码。语言包缺失时会把
`chi_sim` 回退成 `eng` 并在结果里提示。

从 Finder 双击启动时进程拿不到 shell 的 `PATH`，所以程序会自己去常见位置找
tessdata（`/opt/homebrew/share/tessdata`、`/usr/local/share/tessdata`、
`/usr/share/tesseract-ocr/*/tessdata`、`C:\Program Files\Tesseract-OCR\tessdata`）。
装在别处就设一下环境变量：

```bash
export TESSDATA_PREFIX=/你的/路径/tessdata
```

界面右下角会写明当前状态：可用语言、缺哪个语言包、或者完全没检测到。

## 命令行

```bash
# 批量处理到指定目录
pdf-redactor-cli ~/待处理 -o ~/已打码

# 扫描件 + 中英文 OCR，删掉链接与隐藏文字
pdf-redactor-cli 合同.pdf -o out --ocr --ocr-lang chi_sim+eng --remove-links --remove-hidden

# 只看会命中什么，不动文件
pdf-redactor-cli scan 简历.pdf --json

# 用界面上导出的规则集
pdf-redactor-cli 名单.pdf -r my-rules.json --suffix _脱敏
```

退出码：`0` 全部成功；`1` 有失败或自检残留；`2` 没找到可处理的 PDF。

## 界面快捷键

| 快捷键 | 作用 |
| --- | --- |
| `Ctrl/⌘ + O` | 添加文件 |
| `Ctrl/⌘ + Shift + O` | 添加文件夹 |
| `Ctrl/⌘ + R` | 开始打码 |
| `Ctrl/⌘ + E` | 新建规则 |
| `F5` | 重新扫描当前文件 |

## 输出规则

- 默认写到「与源文件相同目录」，文件名加 `_已打码` 后缀；也可以指定输出目录。
- 目标文件已存在时自动递增编号（`_已打码`、`_已打码_2`…），不会覆盖任何已有文件；
  命令行要覆盖请显式加 `--overwrite`。
- 后缀留空且不指定输出目录时会拒绝执行，避免把源文件写坏。

## 它不做什么

- **不做不可逆的加密或签名**：PDF 数字签名在打码后会失效，这是任何改动都会导致的结果。
- **不联网、不上传**：没有账号、没有云端、没有遥测。规则和设置只存在本机配置目录。
- **不保证 100 % 检出**：正则靠上下文，遇到非常规排版（竖排、艺术字转曲、手写照片）可能漏。所以默认开「打码后自检」，并在结果里提示疑似扫描件。对外发布前请人工翻一遍成品。
- **不处理加密 PDF**：需要打开密码的文件请先去密码。
- **OCR 可能带位置偏差**：识别框来自 Tesseract，字体极小或倾斜时框会略偏，建议配合「块外扩」使用。

## 实现要点

| 模块 | 职责 |
| --- | --- |
| `pdf_redactor/rules.py` | 规则模型、二次校验、规则集读写 |
| `pdf_redactor/detect.py` | 用 `rawdict` 取逐字符 bbox，按行合并成打码矩形 |
| `pdf_redactor/redact.py` | 加 redaction 标注 → apply → 清理元数据/附件/表单 → 保存 → 自检 |
| `pdf_redactor/ocr.py` | 探测 Tesseract 与语言包 |
| `pdf_redactor/jobs.py` | 扫描线程与批量线程（Qt 后台线程） |
| `pdf_redactor/ui/` | PySide6 界面：三栏布局、预览高亮、规则编辑 |
| `pdf_redactor/cli.py` | 命令行入口 |
| `launcher.py` | PyInstaller 入口（绝对导入） |

关键几步：

1. `page.get_text("rawdict")` 拿到每个字符的 bbox（跨 span 也能贴合）。
2. 命中区间按行聚类成若干矩形，交给 `page.add_redact_annot()`。
3. `page.apply_redactions(images=PIXELS, graphics=REMOVE_IF_COVERED, text=REMOVE)` 删除字形与像素。
4. `doc.scrub(...)` 清掉元数据、附件、JS、隐藏文字、表单。
5. `doc.save(garbage=4, deflate=True)` 完整重写（绝不增量保存），确保被删对象不再落盘。
6. 重开成品再扫一遍做自检。

## 测试

```bash
.venv/bin/python -m pytest tests -q
# 或
.venv/bin/python tests/test_core.py
```

30 个用例，覆盖：校验位算法、正则分组与字面量匹配、标签取值不越过下一个标签、
矩形贴合页内、正文文本确实消失、保留末位、表单域与元数据清理、扫描件识别、OCR 命中、
损坏文件报错、输出重名递增、手动选区（点选 token / 只打选区）、
取消规则命中后既不打码也不报残留、规则集升级合并（保留用户启停状态、幂等）。

## 配置位置

| 平台 | 目录 |
| --- | --- |
| macOS | `~/Library/Application Support/PDFRedactor` |
| Windows | `%APPDATA%\PDFRedactor` |
| Linux | `~/.config/pdf-redactor` |

里面是 `settings.json` 与 `rules.json`。设置环境变量 `PDF_REDACTOR_HOME` 可指向别处（便携用法）。

## 许可

**AGPL-3.0-or-later**（GNU Affero General Public License v3 或更高版本），完整条款见 [LICENSE](LICENSE)。

为什么不是 MIT：打码引擎依赖 **MuPDF**（通过 PyMuPDF 调用），MuPDF 采用 AGPL-3.0 或 Artifex 商业许可。
本项目的二进制里随包分发了 `libmupdf`，因此整体必须按 AGPL 发布——
简单的说：**你可以自由使用、修改、再分发（含商用），但如果修改后对外提供，必须同样开放源码**；
如果把它做成在线服务，还要按 AGPL 第 13 条向使用者提供源码。

第三方组件（MuPDF / Qt / Python）的许可、源码获取方式和替换说明，见 [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)。

**想在闭源产品里用？** 需要先向 [Artifex](https://artifex.com/licensing/) 购买 MuPDF 商业许可，
之后可联系作者就本项目代码另行商洽 MIT/Apache-2.0 的宽松授权（dual licensing）。
