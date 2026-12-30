[English](README.md) | **简体中文**

![Physics Exam Standardizer — 一份题面，教师版和学生版两份输出](assets/cover.svg)

# 物理试卷标准化

[![公开仓库检查](https://github.com/IcarusIVXcjk/physics-exam-standardizer-skill/actions/workflows/public-checks.yml/badge.svg?branch=main)](https://github.com/IcarusIVXcjk/physics-exam-standardizer-skill/actions/workflows/public-checks.yml)　[AGPL-3.0-only](LICENSE)　·　[下载项目 ZIP](https://github.com/IcarusIVXcjk/physics-exam-standardizer-skill/archive/refs/heads/main.zip)

把有手写痕迹、公式和实验图的中国初高中物理试卷，整理成两份可编辑的 Word 文档。教师版随题附答案和解析，学生版在卷末附空白答题卡。两版共用同一份题面，改一次题干就能重新生成两份成品。

**Windows · WPS 文字 · PowerShell 7 · Python 3.12**　｜　[安装与自检](环境.md) · [跑三题示例](examples/first-run/README.md) · [盲测结果](docs/benchmark/README.md) · [使用边界](docs/privacy.md)

支持用中文或英文向 Agent 描述任务。演示题、标注语法和两版成品保留中文，尚未验证英文试卷和海外排版规范。

## 看看交付物

下面是[三道演示题](examples/first-run/paper.txt)在 WPS 中实际输出的页面节选。点击可放大。演示题由 AI 辅助编写，未取自盲测试卷。

| 教师版 · 逐项分析与解题过程 | 学生版 · 题面 |
| :--- | :--- |
| [![教师版展示选择题逐项分析、填空答案和计算题步骤](assets/teacher.png)](assets/teacher.png) | [![学生版留空答案和计算结果](assets/student.png)](assets/student.png) |

<details>
<summary>查看学生版第 2 页的答题卡</summary>

[![选择题格、带单位的填空线和两个独立的计算区](assets/answer-sheet.png)](assets/answer-sheet.png)

</details>

## 第一次使用

下载 ZIP 后，将包含 `SKILL.md` 的文件夹改名为 `physics-exam-standardizer`。也可以直接按[安装说明](环境.md)克隆到同名目录。

1. 按[安装说明](环境.md)准备 Windows 环境，运行 `./scripts/run.ps1 doctor`。完整分页检查需要本机 WPS 文字的 COM 接口。只安装 Word 无法完成这一步。
2. 用[三题示例](examples/first-run/README.md)验证公式、分页、答案隔离和双版交付。这一步已有标注，无需把真实试卷发给模型。
3. 将本目录作为 `physics-exam-standardizer` 接入支持本地文件和命令执行的 Agent，或让它先读取 [SKILL.md](SKILL.md)。把原卷副本放在仓库外，再发出任务。

> 使用 physics-exam-standardizer 处理我指定的物理试卷副本。先核对页序、题号和所有题图。无法辨认的条件请按题号列出，等我确认。生成教师版和带空白答题卡的学生版 DOCX，交付前告诉我哪些地方需要人工复核。

安装好依赖后，保存并关闭 WPS 文档。在仓库根目录的 PowerShell 7 里运行一条命令，就能用三题示例生成校样。

~~~powershell
./examples/first-run/try.ps1
~~~

终端会显示教师版和学生版 PDF 的路径。打开两份文件，可以检查同一道题的解析、分式和留白。此示例只用随附的题面和答案，输出到独立临时目录。

Agent 负责识别内容、解题、标注和复核。脚本接收标注、题图及答案清单，负责生成和检查文档。直接把 PDF 作为 `build_editions` 的第一个参数会失败。

## 从输入到交付

| 环节 | 程序负责 | 人工与 Agent 重点核对 |
| --- | --- | --- |
| [原卷与题图](references/原卷识别和裁图.md) | 区分数字 PDF、扫描页和 DOCX，记录图源 | 错页、笔迹、图号、坐标轴、实验连线 |
| [可编辑公式](references/标注与公式.md) | 生成原生 OMML，检查公式残留与单位 | 正负号、分式范围、上下标 |
| [版式与分页](layout/排版标准.md) | 在 WPS 读取书签和页码，核对题目与作答区 | 图线清晰度、实际书写空间 |
| [双版验收](references/双版作业清单.md) | 回读两版题面，检查答案图隔离、门禁状态和文件哈希 | 原题是否保真、答案是否可靠、印出来能否使用 |

机器检查通过后仍需看校样。尤其要检查会改变物理条件的细节，例如力的方向、作用点或图线截距。

## 一次盲测发现了什么

一份 4 页、37 题的手写扫描卷，三个模型各交付一对 DOCX。三家的选项与数值结果一致，但有一份解析把两个不同的横截距读成相等。只比答案字母就会漏掉这个错误。

| 模型 | 推理强度 | 教师版 | 学生版题面 | 答题卡 |
| --- | --- | ---: | ---: | ---: |
| 6.3 Astra | High | 11 页 | 6 页 | 5 页 |
| Gemini Neon | High | 13 页 | 8 页 | 5 页 |
| Kimi K3.1 Pro | High | 13 页 | 9 页 | 6 页 |

[阅读中文摘要](docs/benchmark/README.md) · [下载英文离线报告](https://raw.githubusercontent.com/IcarusIVXcjk/physics-exam-standardizer-skill/main/docs/benchmark/index.html)（保存为 HTML 后打开）

这是单卷观察，每个模型只测了一次。模型设置由组织者提供，参测方参与了复核。报告只公开测量结果、文字分析和新绘示意图。原卷、笔迹、模型生成的六份文件和原图对照均未发布。

## 文档与反馈

- [启动与排错](环境.md) · [Skill 工作流程](SKILL.md) · [排版参数](layout/README.md) · [交互架构图](架构图.html)（下载后离线打开）
- [报告问题](https://github.com/IcarusIVXcjk/physics-exam-standardizer-skill/issues/new/choose)时，请用自拟题目复现。不要附真实学生作业、未公开试卷、完整日志或带身份信息的截图。
- 公开仓库的自动检查覆盖 Skill 元数据、命令入口、文档链接、演示数据和发布范围。真实的 WPS 分页由本地示例验证。

## 许可与隐私

原创代码、Skill 指令和排版规则采用 [AGPL-3.0-only](LICENSE)。[第三方依赖](THIRD_PARTY_NOTICES.md)各有其许可。使用者需自行确认试卷和题图的使用权限。公开报告中的图仅用于解释分析，未提供原始样本授权。详见[隐私与材料说明](docs/privacy.md)。

本项目文档、演示题和评测摘要含 AI 辅助生成内容。
