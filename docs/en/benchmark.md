[Physics Exam Standardizer](../../README.md) · **English** | [简体中文](../benchmark/README.md)

# Blind test 01 · When the answers agree, check the diagrams

[Save the illustrated report](https://raw.githubusercontent.com/IcarusIVXcjk/physics-exam-standardizer-skill/main/docs/benchmark/index.html) · [HTML source](../benchmark/index.html) · [Try a separate practice paper](quick-start.md)

Save `index.html` and open it in a browser. It works offline without external scripts, web fonts or source scans. AI assisted with the analysis and newly drawn illustrations.

## What was measured

Three models each produced a teacher and a student DOCX from one four-page physics scan with 37 questions, handwriting, page-order problems and rotated pages. WPS pagination records and document structure checks gave the following results.

| Model | Reasoning effort | Teacher pages | Student questions | Answer sheet | Total pages | Equation objects, teacher / student |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 6.3 Astra | High | 11 | 6 | 5 | 22 | 274 / 170 |
| Gemini Neon | High | 13 | 8 | 5 | 26 | 296 / 142 |
| Kimi K3.1 Pro | High | 13 | 9 | 6 | 28 | 213 / 130 |

Each teacher file contained 37 answers and 40 explanations of individual options. Each student file included six blank drawing areas. Checks found no identical teacher answer image files or solution headings in the student files. Equation counts depend on how expressions are grouped and cannot measure quality.

## What a reviewer could miss

- **Q20.** Astra drew two force arrows on the same line. Neon separated them. Kimi placed the arrows away from the object. Check direction, point of application and readability separately.
- **Q21, Q27 and Q29.** Kimi tilted a vector, omitted a normal force and reversed a push. A mirrored drawing can preserve relative magnitudes while reversing a direction.
- **Q33.** The printed grids measured 57, 64 and 62 mm across, in table order. Equal-width web thumbnails hide the difference.
- **Q36.** The source had ambiguous figure labels. The organizer confirmed figure c with horizontal axis `1/m` for part 3 and figure d for part 4. All three graphs showed distinct horizontal intercepts. Kimi's explanation treated them as equal while still selecting the same option.
- **Q37.** Two panels shared 72 mm in Astra. Neon used 58 and 59.3 mm separately. Kimi's combined image spanned 120 mm. Review the print size.

## Limits

The organizer provided model labels and reasoning settings. Each model ran once, and a participant helped review the outputs. Follow-up prompts may have differed. There was no independent answer key, common timing protocol or repeated trial. These observations cannot establish a ranking or a general accuracy rate.

Only measurements, analysis and newly drawn illustrations are public. The scans, source figures, handwriting, file hashes and six outputs remain private. Readers cannot independently replay the blind test. The [three-question demo](quick-start.md) tests document generation separately. See [material permissions](privacy.md).
