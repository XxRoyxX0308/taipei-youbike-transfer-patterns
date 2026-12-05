# Data

Data files are **not** stored in Git. Rebuild them with:

```bash
ybp collect   # download raw sources, record retrieval time and SHA-256 in manifest.json
ybp verify    # check that local files match the manifest
```

| Directory | Content | In Git |
|---|---|---|
| `manifest.json` | Provenance of every raw file (URL, time, hash, licence) | yes |
| `raw/` | Untouched downloads | no |
| `interim/` | Cleansed, typed tables and the cleansing report | no |
| `processed/` | Analysis-ready joined tables and Spark counts | no |

See [`docs/data_dictionary.md`](../docs/data_dictionary.md) for every table and column,
and [`docs/data_governance.md`](../docs/data_governance.md) for licences and provenance.
