[Physics Exam Standardizer](../../README.md) · **English** | [简体中文](../../references/双版作业清单.md)

# Answer file and response areas

Keep one UTF-8 JSON file in the job directory. Use the full paper title and exactly the question IDs in the [annotations](annotation.md). Prefer verified answers and retain existing explanations. If the paper has no key, solve each question independently, recalculate and record the source. The [bundled answer file](../../examples/first-run/answers.json) is ready to run with the demo.

Use the same equation syntax in `answer`, each `option_analysis` entry, `explanation` and `responses[].units`. Examples include `[[公式]]t_a[[/公式]]`, `[[公式]]v_1[[/公式]]` and `[[公式]]v_声[[/公式]]`. Correct bare subscripts at the reported question, field, line and column (starting at 1). Figure and table filenames and answer provenance are outside this text check.

For open questions, put a continuation on a new line in `answer` or in `explanation`. Avoid duplicating it. Explicit section headings determine single or multiple selection. For mixed or ambiguous sections check the source directly.

## Example structure

The first item explains a multiple-choice problem about parallel circuits. The second pairs two blanks with a drawing. The third specifies separate writing heights. This illustration references assets you would supply yourself. Preserve the literal Chinese markers and JSON keys.

~~~json
{
  "title": "物理排版示例卷",
  "questions": {
    "1": {
      "source": "原卷第 4 页",
      "answer": "BD",
      "option_analysis": {
        "A": "两电阻并联，支路电压相等，电流未必相等。",
        "B": "并联电路两支路的端点相同，因此[[公式]]U_1=U_2[[/公式]]。",
        "C": "支路电压相同，电阻较大的支路电流较小。",
        "D": "每增加一条并联支路，在总电压不变时干路电流增大。"
      }
    },
    "2": {
      "source": "AI 解答并复算",
      "answer": "（1）2 秒，4 米（2）图像如下。\n〔答图2-1〕",
      "responses": [
        {"label": "（1）", "type": "blank", "units": ["秒", "米"]},
        {"label": "（2）", "type": "draw", "file": "空白坐标.png", "width_mm": 105}
      ]
    },
    "3": {
      "source": "原卷参考答案",
      "answer": "（1）4 A（2）16 W\n解析另起一段。",
      "responses": [
        {"label": "（1）", "type": "work", "mm": 40},
        {"label": "（2）", "type": "work", "mm": 65}
      ]
    }
  }
}
~~~

## Teacher diagrams

Put approved images in `答案图/` beside the JSON file or set `--answer-assets`. The example needs `答案图/q2-1.png`. Keep the student's blank `空白坐标.png` in the card assets, separate from the solution.

- Use `q<question>-<index>.png`, `.jpg` or `.jpeg`. Start at 1. Reference each image once, in order, as `〔答图2-1〕`, `〔答图2-2〕` and so on. Give each job its own directory.
- Insert a marker in `answer`, `explanation` or an option analysis, outside equation tags. An image can be the entire answer, e.g. `"answer": "〔答图2-1〕"`, except that choice answers contain only letters.
- A marker on its own line centers the diagram. Use that for circuits and wiring. Small images can also sit inline. Preserve aspect ratio. Markers do not count towards handwriting space.
- Missing, duplicate, cross-question or unused images and leftover markers block delivery. Check `answer_images` in `verify_report.json` for filenames and hashes. Inspect text-only answers to drawing tasks for missing diagrams. Review line work, physical correctness and crop boundaries.

## Match questions to responses

- **Choices.** Put only selected letters in `answer`. Explain every option in `option_analysis` with reasoning, calculations or counterexamples. The program adds 应选 (select) or 不选 (do not select). When the prompt asks for a false statement, explain the error in the selected option. Complete old manifests before building.
- **Calculations and reasoning.** A choice box is automatic. Add `{"type":"reason"}` for a justification. Calculation questions can omit `responses`. For `work` and `reason` an explicit `mm` overrides the estimate from the answer and derivation. Organize explanations by part.
- **Multiple blanks.** Match part numbers in the question, answer and explanation, e.g. `（1）小　相平\n（2）深度`. Within a part, separate answers with full-width spaces, tabs, newlines or semicolons. Use a single ordinary space between a number and its unit. Only `answer` determines blank length. Check warnings, repair separators or labels and regenerate.
- **Experiments and diagrams.** List each task. For `blank` supply a `units` entry per blank, using `""` for no unit. Compound units can contain equation tags. Use `draw` for a blank image and `table` for a DOCX with one editable table, e.g. `{"label":"（3）","type":"table","file":"实验空表.docx"}`. Repeat `label` for multiple tasks in one part. Check every student asset for answers and comments.
- **Shared figures.** Set `"figure_count":2` in the question for a combined image with two independent panels. Reference the image once. The program can detect labels such as 图甲 and 图乙 or 图(a) and 图(b). Count unlabeled panels manually. An explicit count wins. Exclude option-only images. Several curves on one set of axes count as one.
- **Dimensions.** Override widths at the top level with `"figure_width_cm":{"电路.png":9.5}`. Combined figures normally use a full line. Remove stale narrow limits from reused jobs. Keep paper figures separate from blank card assets. Table fragments must contain a single editable data table without images, links or comments.

Build in a fresh directory. Open proofs read-only and compare the paper, answers, figures and blank areas to the source. Regenerate after changes. With figures, `--no-ocr` is for tests only. Follow the [delivery and archive checks](workflow.md) before releasing the pair.
