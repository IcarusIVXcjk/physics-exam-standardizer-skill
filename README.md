**English** | [简体中文](README.zh-CN.md)

![Physics Exam Standardizer — one paper, a teacher edition and a student edition](assets/cover.svg)

# Physics Exam Standardizer

[![Public checks](https://github.com/IcarusIVXcjk/physics-exam-standardizer-skill/actions/workflows/public-checks.yml/badge.svg?branch=main)](https://github.com/IcarusIVXcjk/physics-exam-standardizer-skill/actions/workflows/public-checks.yml) · [AGPL-3.0-only](LICENSE) · [Download ZIP](https://github.com/IcarusIVXcjk/physics-exam-standardizer-skill/archive/refs/heads/main.zip)

Turn a **Chinese middle or high school physics exam** into two editable DOCX files. The teacher edition explains each answer, including why each multiple-choice option is right or wrong. The student edition keeps the questions together and ends with a blank answer sheet for handwritten work.

Both editions use the same question text, diagrams and editable equations. Correct a transcription once and rebuild both files.

**Windows · WPS Writer (COM) · PowerShell 7 · Python 3.12**

[Install](docs/en/installation.md) · [Try three questions](docs/en/quick-start.md) · [Read the blind test](docs/en/benchmark.md) · [Protect student data](docs/en/privacy.md)

> You can ask your agent in English or Chinese. The exam content, layout conventions and output labels are Chinese. English-language exams and other school systems have not been validated.

## See the same question in both editions

These pages come from the [included practice paper](examples/first-run/paper.txt), rendered in WPS Writer. In question 1, a vehicle travels 24 m in 8 s. Look for the fraction and the explanation of option B on the left, then check that the answer space on the right is empty.

| Teacher · 教师版 | Student · 学生版 |
| :--- | :--- |
| [![Worked solutions, with 24 divided by 8 shown as an editable fraction in the DOCX](assets/teacher.png)](assets/teacher.png) | [![The same three questions with no solutions or prefilled answers](assets/student.png)](assets/student.png) |

<details>
<summary>See the answer sheet (答题卡) on page 2 of the student edition</summary>

[![A box for the option letter, a blank followed by J and two spaces for calculations](assets/answer-sheet.png)](assets/answer-sheet.png)

</details>

## Try it without sharing an exam

1. [Set up the environment](docs/en/installation.md). Name the folder containing `SKILL.md` **physics-exam-standardizer**. Word can edit the DOCX files. The pagination checks require WPS Writer on Windows.
2. Save and close your WPS documents. In PowerShell 7, run the following from the repository root after configuring Python.

~~~powershell
./scripts/run.ps1 doctor
./examples/first-run/try.ps1
~~~

3. Open the two PDF proofs printed by the second command. [Compare the expected answers and export both DOCX files](docs/en/quick-start.md). The demo starts with an annotated paper and verified inputs. It requires no student files, OCR or AI service. If only the model cache check fails, you can still try this text-only example.

## Use a paper of your own

Register the repository root as a local skill in an agent that can read files and run commands, or ask it to read [SKILL.md](SKILL.md). Keep an authorized copy of the paper outside this repository. [Check what your agent can send to external services](docs/en/privacy.md) before sharing any material.

> Use $physics-exam-standardizer on my copy of this Chinese physics exam. Check page order, numbering and every diagram. List uncertain readings by question number in English and wait for my confirmation. Keep the exam in Chinese. Produce a teacher DOCX with worked solutions and a student DOCX with a blank answer sheet. Flag anything I should verify before printing.

The agent reads the paper, solves questions, prepares annotations and reviews the results with you. The build command takes **annotations, a figure directory and an answer file**. Passing a PDF straight to `build_editions` will fail.

| Stage | Automated checks | What to check by eye |
| --- | --- | --- |
| [Source pages and diagrams](docs/en/figures.md) | Page type, crop records and source files | Missing pages, handwritten marks, axis labels and circuit connections |
| [Editable equations](docs/en/annotation.md) | Native Office Math (OMML), units and unparsed symbols | Minus signs, fraction boundaries and subscripts |
| [Layout and pagination](docs/en/typesetting.md) | WPS bookmarks, page breaks and writing areas | Fine lines, legibility and room to write |
| [Both editions](docs/en/answers.md) | Question order, solution images, answer spaces and file hashes | Physical reasoning, answer accuracy and blank diagrams |

## What the blind test caught

Three models each processed the same four-page scan with 37 questions. All three agreed on the choices and numerical results. One solution still treated two distinct horizontal intercepts as equal. Checking only the final answers would have missed it.

| Model | Reasoning effort | Teacher pages | Student question pages | Answer sheet pages |
| --- | --- | ---: | ---: | ---: |
| 6.3 Astra | High | 11 | 6 | 5 |
| Gemini Neon | High | 13 | 8 | 5 |
| Kimi K3.1 Pro | High | 13 | 9 | 6 |

[Read the findings and limitations](docs/en/benchmark.md) · [Save the illustrated HTML report](https://raw.githubusercontent.com/IcarusIVXcjk/physics-exam-standardizer-skill/main/docs/benchmark/index.html) and open it offline.

Each model ran once. The organizer supplied the model labels and settings, and a participant helped review the results. The public report uses measurements and newly drawn illustrations. The original scan, handwriting and six output files remain private.

## Documentation and feedback

- [How the skill works](docs/en/workflow.md) · [Layout settings](docs/en/layout.md) · [Troubleshooting](docs/en/installation.md#troubleshooting)
- [Report a problem or suggest a feature](https://github.com/IcarusIVXcjk/physics-exam-standardizer-skill/issues/new/choose) in English or Chinese. Use an invented question. Keep real exams, student work, private paths, raw logs and identifying screenshots out of public issues.
- CI checks the skill metadata, command list, documentation links, demo inputs and publication boundaries. Actual pagination requires a local WPS session.

## License and materials

The original code, skill instructions and layout rules use [AGPL-3.0-only](LICENSE). [Third-party components](docs/en/third-party.md) have their own terms. Check your rights to the papers and figures you process. See [privacy and permitted use](docs/en/privacy.md) for the separate scope of the demo and report.

AI assisted with the documentation, practice questions and evaluation summary.
