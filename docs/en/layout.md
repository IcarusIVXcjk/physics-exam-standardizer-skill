[Physics Exam Standardizer](../../README.md) · **English** | [简体中文](../../layout/README.md)

# Shared DOCX layout settings

The standardizer and a question-bank workflow can use the same [print rules](typesetting.md) and [paper-layout.json](../../layout/paper-layout.json). One starts with an existing paper, the other with selected questions. Both need a common question body, verified answers and a list of response tasks.

## Reading the settings

1. Read the JSON as UTF-8 and record its version. The [layout directory](../../layout) can travel with another project without the OCR models, question bank or private assets.
2. Keys ending in `_mm` use millimetres. Keys ending in `_pt` use points. Explicit response dimensions for a question override `answer_sheet.trial_defaults`.
3. The generator reads paper dimensions, fonts, figure sizes, mathematical unit symbols and answer sheet defaults. Check items in `review.pending` against a printed sample.
4. Edition content, question structure and page-break constraints also depend on the generator and verification code. Review both when changing those rules.

The directory alone provides parameters and requirements. Use the [complete workflow](workflow.md) to produce documents. Other projects need their own integration.
