[物理试卷标准化](README.zh-CN.md) · [English](docs/en/third-party.md) | **简体中文**

# 第三方依赖与许可

本仓库的原创代码、Skill 指令及排版规则采用 [AGPL-3.0-only](LICENSE)。下表对应 [Python 直接依赖清单](scripts/requirements.txt)，供安装和分发前核对。仓库不内置这些库、模型权重、操作系统或办公软件。

| 组件 | 锁定版本 | 许可信息与上游 |
| --- | --- | --- |
| NumPy | 2.3.5 | [BSD 系列许可及随附组件声明](https://github.com/numpy/numpy/blob/main/LICENSE.txt) |
| OpenCV contrib Python | 4.10.0.84 | [Python 打包代码及二进制组件说明](https://github.com/opencv/opencv-python#licensing)，含 OpenCV 的 Apache-2.0 及其他声明 |
| PaddleOCR | 3.7.0 | [Apache-2.0](https://github.com/PaddlePaddle/PaddleOCR) |
| PaddlePaddle | 3.3.1 | [Apache-2.0](https://github.com/PaddlePaddle/Paddle) |
| PaddleX | 3.7.2 | [Apache-2.0](https://github.com/PaddlePaddle/PaddleX) |
| Pillow | 13.0.0 | [MIT-CMU](https://github.com/python-pillow/Pillow/blob/main/LICENSE) |
| PyMuPDF | 2.1 | [上游双许可说明](https://github.com/pymupdf/PyMuPDF#licensing)，GNU AGPL v3 或 Artifex 商业许可 |
| python-docx | 1.2.0 | [MIT](https://github.com/python-openxml/python-docx/blob/master/LICENSE) |

- 此清单不替代各版本附带的许可正文，也未列出全部间接依赖。重新打包时请核查实际安装包、二进制文件、字体和模型的权利声明，保留适用通知。
- 本项目直接导入 PyMuPDF。部署、修改或重新分发组合软件前，请核实适用的源码提供义务，尤其是通过网络提供修改版服务的情形。另见 [Artifex 授权说明](https://artifex.com/licensing)。
- WPS 文字由用户单独安装并依法使用。对 WPS、Word 及模型名称的提及仅用于说明兼容性或记录测试条件。第三方名称及商标归各自权利人所有。
- [试卷材料与评测的使用范围](docs/privacy.md)单独说明。
