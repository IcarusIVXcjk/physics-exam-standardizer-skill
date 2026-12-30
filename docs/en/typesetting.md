[Physics Exam Standardizer](../../README.md) · **English** | [简体中文](../../layout/排版标准.md)

# Print layout for Chinese physics exams

Both editions share the [same settings](../../layout/paper-layout.json), title stem, numbering, order, marks, question text, options, parts, equations and figures. Compare corresponding content even when page numbers differ.

## What appears in each file

**Teacher · `卷名（教师版）.docx`** — Start a new paragraph headed `【参考答案】` after the complete question. For choices, give the letters after all options and justify each selection and rejection in order. Correct false relationships and respect negative wording. Answer multipart questions after the final part, by part number. Preserve existing explanations. Omit the answer sheet.

**Student · `卷名（学生版）.docx`** — Remove filled answers, keys, explanations, handwriting and revealing comments. Keep hints, empty parentheses, blanks and necessary charts. Append a handwritten answer sheet on a new page of the same document.

Prefer teacher corrections and verified source answers. Independently solve and recalculate missing answers, recording provenance privately. Student responses cannot serve as the key. Check option letters against content, and calculations against values, units and direction. Escalate ambiguity with the question number and evidence. Keep provenance and internal IDs off the student paper.

## Paper and typography

Use portrait A4, one column and 18 mm margins. Set the title in bold 16 pt SimSun (宋体), section headings in bold 10.5 pt and body text in 10.5 pt with 1.15 line spacing. Bold the question number on the same line as the first paragraph. Keep the header, instructions, response requirements and marks. Use editable OMML, stacked mathematical fractions, slashes for units and superscripts for powers.

## Pagination

- Keep both bodies compact. Avoid scratch-work spacing and page breaks based only on question type. Preserve original blanks, charts and drawing conditions.
- Teacher questions flow across pages as needed, including options, answers and explanations. Keep each image intact. Avoid moving an entire question just because it cannot fit in the remaining space.
- Keep each student and internal proof question together, including options, diagrams, tables, parts and notes. Move the whole question to the next page when necessary. Natural whitespace is acceptable.
- If a complete question still exceeds a fresh page, optimize the arrangement first. If it remains too tall, record its number, height and cause for the teacher. Avoid automatic splitting, omissions or illegible scaling.
- Complete both bodies before adding the student sheet. Keep one question inventory, source asset set and approved answer set. Match numbers across all three locations.

## Choices and figures

Count shared panels independently of file count. A photo beside a trajectory plot counts as two, four numbered panels as four and multiple curves on the same axes as one. Keep option-specific images with their options. Preserve interleaved content and requests for justifications.

| Case | Arrangement |
| --- | --- |
| No shared figure | Borderless 2 × 2 grid with A and B above C and D. Allow wrapping. Teacher rows may continue on another page. |
| One shared figure | Full-width stem. Stack four choices on the left and center a proportional inline figure on the right. Size columns for the longest choice and the image. |
| Multiple shared figures | Center figures below the stem in source order. Use the full width for a combined image. Place the 2 × 2 choices below, followed by teacher explanations. |
| Four image-only choices | One row of four equal columns, labeled and centered, up to 36 mm high. Keep the row intact. Return to 2 × 2 if choice text is long. |
| Extended response or experiment with one shared figure | Full-width stem, parts on the left and centered figure on the right. Short teacher answers can use spare left-column space. Put other answers after the table. Long teacher parts can continue. Keep the student stem and figure row together. |
| Mixed material | Preserve positions for part-specific figures and data tables. Keep related panels together. Use full width when small details would suffer. Editable cells prevent floating images from drifting. Editor gridlines do not print. |

Crop spare margins only after [checking boundaries](figures.md). The generator uses pixel dimensions and aspect ratio. Allow padding. The default target for a side image in a choice question is within 66 × 45 mm. The layout generator supports `--fig-width-cm filename:width`. Use standalone placement when the side column is too narrow. Judge scales, captions, arrows, wires and small letters on the WPS proof.

## Handwritten answer sheet

Use the full title plus 答题卡 and a name field. A teacher should be able to grade the entire paper using the sheet alone. Print part numbers by default. Only the dimensions estimated from teacher answers carry over. Keep each question's response areas together, adding pages when needed.

| Task | Space to provide |
| --- | --- |
| Single or multiple selection | Numbers above handwritten letter boxes. Allow ABCD for multiple selections. |
| Choice with justification | A choice box and reasoning area under the same number. |
| Fill-in | One line per blank in original order. Print the stated unit once. |
| Experiment, drawing or table | Blank axes, diagrams, wiring templates or editable tables for each part. |
| Calculation or application | Continuous space for equations, derivations and explanation. |

Estimate each blank from its answer alone, excluding teaching commentary and markup. Round up in steps of eight full-width characters with a minimum of eight and a maximum of 32 per line. Continue longer answers on another line.

For reasoning and calculations, allow room for both the result and the longer working or explanation, with extra height for fractions. For a justified choice use the specific justification or selected options' reasoning. Explicit heights take precedence.

With only a short result and no working, reserve at least 32 mm for a calculation part, 72 mm for an unpartitioned long problem and 24 mm for reasoning. Flag uncertain alignments and use defaults. Report the question number if it exceeds a page.

Initial estimates use 5.5 mm per Chinese character, 20% extra space and 9 mm line height. See `answer_sheet.handwriting`. Check longer valid solutions against WPS proofs and an actual handwriting trial.

## Acceptance

Render both editions in WPS. Check question start and end bookmarks and response areas against actual pages. Move split student or internal questions intact and render again. A blank-page check alone cannot establish this.

Review every page for type, math, figures, breaks and unexpected whitespace. Check each teacher answer against its question. Look for leaked answers, missing units or blanks, filled templates and the student sheet's page break. Match order, marks and assets to the current input. Keep the clean body, proofs, figures, annotations and reports in the working area. Archive only the approved pair under the [delivery rules](workflow.md).
