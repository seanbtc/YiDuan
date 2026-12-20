# data/

- `notes.jsonl`：自录断辞（append-only；只存你自己的文字，无版权文本）。
  - 未命中时不会创建文件；首次 `/断辞 ...` 或 `run.py notes add` 时生成。
  - 该文件随仓库版本化（个人断辞积累）。
- 运行态记录（`records.db` / `records.jsonl`）在 `runtime/`，已 gitignored。
