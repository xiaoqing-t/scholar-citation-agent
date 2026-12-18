# 俞凯引用意图联合判断实验

206 篇论文的五折实验使用 AI 参考标签。规则开发参考过本批错例，分数仅用于开发集对照。

- `inputs.json` 和 `features.npz` 保存实验输入与冻结向量。
- `table_index.json` 按代表作和 arXiv 编号保存表格片段，供联合规则核查。
- `review.json` 保留原判、补判依据和建议。
- `metrics.csv` 和 `repeated.csv` 分别记录主划分及十次重复五折结果。

复现方法见[项目说明](../README.md)。
