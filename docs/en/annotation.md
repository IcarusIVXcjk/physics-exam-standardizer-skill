[Physics Exam Standardizer](../../README.md) · **English** | [简体中文](../../references/标注与公式.md)

# Annotating questions and equations

Open the [three-question source](../../examples/first-run/paper.txt) alongside this guide. The annotation file is UTF-8. Chinese markers, punctuation and full-width spaces carry meaning. Keep them intact even when discussing a job in English.

## Structure

| Input | Meaning |
| --- | --- |
| `[[卷头结束]]` | End of the title and exam instructions. Put it on its own line. |
| `1.` or `17.（12分）` | Question number, optionally with the stated total marks. |
| `（1）` | Original part number. Keep the order and any section instructions. |
| `[[题图]]diagram.png[[/题图]]` | One figure on its own line at the point of use. |
| `[[表格]]table.docx[[/表格]]` | One editable table fragment on its own line. |
| `[[待确认]]印刷模糊，请核对原卷[[/待确认]]` | Unreadable print awaiting confirmation. Use plain text inside. Hold the final edition. |

Start each section note in a separate paragraph. Prefer a line containing only the question number. If the opening text starts with a digit, use a separate line or a space after the number. A leading `2.5 秒` is a decimal. Parts and choices help classify scored questions.

Give each option its own line with the original `A.` through `D.` labels. For fill-in lines use two or more consecutive full-width spaces (U+3000). The spaces in choice parentheses stay unlined. Preserve requests for reasoning and writing lines after the last option.

Use unique filenames in flat asset directories. For a shared diagram, put the marker after the complete stem and before the first part. Give each part its own line. Keep part-specific images with that part. Check every caption, paragraph after an image and option association. Stop delivery if anything is missing. Put solutions in the [answer file](answers.md).

## Read against the original

Check repeated formulas, signs, negatives, parentheses, option letters, values and units. Preserve the original conditions. Check that simplified Chinese conversion has not changed symbols. Zoom in on `c/a`, `o/0`, `l/1`, `b/d`, `p/q`, `g/9`, `s/5` and `z/2`. Compare captions with context. Record the question, location and decision. Flag unresolved conflicts.

## Native equations

- Write `[[公式]]v_1[[/公式]]`. Use explicit indices such as `t_a`, `v_A`, `v_1v_2`, `m/s^2` and `10^(-2)`. Preserve `ab` and `min`. Avoid ambiguous `v1` and `v12`.
- Write a mathematical fraction as `(v_1+v_2)/(2)` and a root as `√(v_1^2+v_2^2)`. Distinguish `(√(A))/(B)` from `√((A)/(B))`. Keep external factors outside, e.g. `R(A)/(B)` or `(A)/(B) R`.
- The closing parenthesis ends the denominator. In `η＝(Q)/(W)×100%＝(2.1×10^5)/(3×10^5)×100%＝70%` both percentages multiply the entire ratio. To multiply inside the denominator, write `(Q)/(W×2)`.
- `[[公式]]v=(Δx)/(Δt)≈8.33 m/s[[/公式]]` should contain one stacked fraction. Units keep their slash and native superscripts. `≈51.6 km/h`, `a=−7 m/s^2` and `1.2×10^(-3) m/s^2` need no stacked fraction. Use `(s)/(t)` to disambiguate a ratio. Check unusual units against the original.

Close every paired marker on the same line, with nonempty content and no nesting. Among double-bracket tags only equation tags belong in answers, analyses, explanations and card units. Convert dollar-delimited mathematics and LaTeX to the prescribed syntax. Check for trailing symbols such as `0.120 m/s$。` and stray Markdown. Preserve legitimate prices such as `$5` and `US$12.50`.

## Find and correct errors

Input errors point to a line or a field such as `第 2 题 option_analysis.B`. Plain `t_a`, `x_AF` and `v_声` outside equations will be flagged. Check the meaning before adding tags. Segment names, units and fill-in lines need no inferred subscripts. `check_units_style` reports numerator and denominator errors, including swallowed numbers and approximation signs.

All three DOCX files run through `check_formulas_all`. `check_plain_formulas` uses question bookmarks and reads paragraphs and tables. `verify_docx_structure` checks equation structure and leftover underscores. Use `check_plain_formulas paper.docx --detail` for context. Fix bare indices at the source and regenerate.

For a separate diagnostic pass on a **copy**, prefix the following commands with `./scripts/run.ps1`. Keep paths outside the repository.

1. Preview `fix_plain_formulas paper.docx --dry-run`. If conversion is needed, remove `--dry-run` and review mixed paragraphs, bold numbers and blank lines. Avoid string replacement in DOCX XML.
2. Run `check_formulas_all paper.docx` and `check_formulas_match annotations.txt paper.docx --figures figures`. Check units, indices, choices and repetition counts. Ratios and dimensionless quantities may legitimately lack units.
3. Run `unify_fonts paper.docx`, inspect heading levels, sizes and spacing, then render fresh proofs. Rebuild and verify final files from the corrected inputs.
