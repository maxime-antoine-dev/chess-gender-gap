# data/

| Path | Committed | Content |
| --- | --- | --- |
| `manifest.csv` | yes | One row per FIDE list analyzed: file name, list month, URL, size in bytes, SHA-256, retrieval time (UTC) |
| `raw/fide/` | no | The 37 zip files as downloaded from FIDE (about 260 MB) |
| `processed/` | no | Parsed lists as Parquet, and the canonical sex of each FIDE ID |

`raw/` and `processed/` hold names and birth years of private individuals and are excluded
by `.gitignore`. Rebuild them with:

```bash
uv run python analysis/01_fetch_data.py
uv run python analysis/02_build_datasets.py
```

The fetch step checks every file against `manifest.csv` and stops on a mismatch. If FIDE
ever republishes a list, the analysis will not silently run on different bytes. To accept a
new version deliberately, delete its row from the manifest and say so in the commit message.

Provenance, field definitions and known defects: [`../docs/data-sources.md`](../docs/data-sources.md).
