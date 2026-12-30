[Physics Exam Standardizer](../../README.md) · **English** | [简体中文](../../THIRD_PARTY_NOTICES.md)

# Third-party software and licenses

The original code, skill instructions and layout rules use [AGPL-3.0-only](../../LICENSE). This table covers the [direct Python dependencies](../../scripts/requirements.txt). The repository does not bundle these packages, model weights, operating systems or office software.

| Component | Pinned version | License and upstream notices |
| --- | --- | --- |
| NumPy | 2.3.5 | [BSD terms and bundled components](https://github.com/numpy/numpy/blob/main/LICENSE.txt) |
| OpenCV contrib Python | 4.10.0.84 | [Packaging and binary notices](https://github.com/opencv/opencv-python#licensing), including Apache-2.0 for OpenCV and other notices |
| PaddleOCR | 3.7.0 | [Apache-2.0](https://github.com/PaddlePaddle/PaddleOCR) |
| PaddlePaddle | 3.3.1 | [Apache-2.0](https://github.com/PaddlePaddle/Paddle) |
| PaddleX | 3.7.2 | [Apache-2.0](https://github.com/PaddlePaddle/PaddleX) |
| Pillow | 13.0.0 | [MIT-CMU](https://github.com/python-pillow/Pillow/blob/main/LICENSE) |
| PyMuPDF | 2.1 | [Dual licensing](https://github.com/pymupdf/PyMuPDF#licensing), GNU AGPL v3 or an Artifex commercial license |
| python-docx | 1.2.0 | [MIT](https://github.com/python-openxml/python-docx/blob/master/LICENSE) |

Consult the license text shipped with each installed version. The table omits transitive dependencies. When repackaging, review the notices for actual packages, binaries, fonts and models and retain applicable notices.

The code imports PyMuPDF directly. Check applicable source distribution obligations before deploying, modifying or redistributing a combined work, especially if you offer a modified version over a network. See [Artifex licensing](https://artifex.com/licensing).

Users install WPS Writer separately under its own terms. References to WPS, Word and models describe compatibility or test conditions. Names and trademarks belong to their owners.

[Exam materials, demo and evaluation report](privacy.md)
