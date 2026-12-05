# Immutable original OpenCity/CPCB CSV intake

This Phase 3 package already contains the eight original CSVs audited in Phase 2. Do not overwrite or re-save them. The pipeline verifies their byte lengths, SHA-256 and MD5 hashes against `data/source_manifest.csv` before it processes any data. If you need to refresh the source files in a later project version, create a new source version and update the manifest deliberately.
