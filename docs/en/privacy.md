[Physics Exam Standardizer](../../README.md) · **English** | [简体中文](../privacy.md)

# Privacy and permission to use materials

## What the repository includes

| Material | Origin and scope |
| --- | --- |
| [Three-question demo](quick-start.md) | Questions and answers written for the project with AI assistance. The three preview images come from WPS proofs of that example. |
| [Blind test summary](benchmark.md) | Measurements, limitations and technical observations on three pairs of files. The new AI-assisted illustrations explain types of errors. They cannot establish what the original images looked like. |
| Kept private | Scans, student handwriting, original diagrams, six real outputs, comparisons containing the original images and their file hashes. There are no public attachments or download links to these materials. |

The [code license](../../LICENSE) covers original code, skill instructions and layout rules. Public documentation and examples let readers inspect, run and verify this project. The code license grants no additional rights to input papers, third-party diagrams, student work, model outputs or the evaluation report. Check the rights and platform terms for each material before reuse.

You may copy, run and adapt [paper.txt](../../examples/first-run/paper.txt) and [answers.json](../../examples/first-run/answers.json) locally to test the workflow. They contain only the three invented questions and their answers. The report uses explanatory drawings in place of output screenshots. Permission to redistribute the original blind test materials has not been established.

**Keep real exams out of public issues and pull requests.** Removing a submission can leave copies in history and forks.

## Before processing a real paper

- Confirm permission to handle the paper, figures, annotations and answer key. School papers may include third-party works. Possession, removal of names or free distribution alone does not demonstrate permission to publish.
- Work on a copy. Remove names, contact details, classes, student and exam numbers, QR codes and identifying marks. Check handwriting, image metadata, comments, revisions, thumbnails, hidden content, headers and footers. Treat identifiable material as personal data.
- For minors, check the applicable basis for processing, notice and guardian consent requirements. Keep real student information out of issues, discussions, CI and logs. Reproduce problems with invented material when identity or permission is unclear.
- Scripts run locally. Agents, model providers, cloud sync, office applications and plug-ins may process data separately. Review service terms, retention, network destinations and cross-border requirements. Send only necessary material to authorized services.
- Have a teacher approve the results. When publishing AI-generated content, follow applicable disclosure and labeling requirements and preserve required provenance information.

## Before publishing

1. Keep originals, working directories, OCR caches, reports containing absolute paths and final files outside the repository.
2. Inspect `git diff --cached --name-status` and `git diff --cached`. Avoid force-adding ignored files. Ignore rules do not protect files already tracked.
3. Review rendered pages, images and diagrams. Check source files for embedded originals, local paths, external links and encoded content. Automated checks cannot establish image content or rights.
4. If sensitive content appears, stop further sharing and contact the maintainer privately. Copies may persist in history, branches or other people's repositories. Keep the material out of public reports.

## References

- [Copyright Law of the People's Republic of China](https://www.ncac.gov.cn/xxfb/flfg/flfg_532/202103/t20210309_50530.html) (Chinese), articles 10, 15, 20, 24 and 26.
- [Personal Information Protection Law of the People's Republic of China](https://sdca.miit.gov.cn/zwgk/fgbz/art/2026/art_3e2ad39014b743d58bab7a6815640aee.html) (Chinese), articles 25, 28, 31, 39 and 73.
- [Chinese measures on labeling AI-generated and synthetic content](https://www.cac.gov.cn/2025-03/14/c_1743654684782215.htm) and [GitHub Terms of Service, section D](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service#d-user-generated-content).

This page describes project practices. Rights and responsibilities depend on the source, use and applicable law.
