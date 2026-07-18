# sha256-manifest

Build and verify SHA-256 manifests for directory transfers. The tool walks a tree, skips hidden and temporary files, records entries in SQLite, and exports a stable text manifest.

python -m manifest_tool.cli build src/ --out manifest.txt --db manifest.sqlite

Verification compares the manifest with the current tree and reports missing, changed, and extra files.

python -m manifest_tool.cli verify src/ manifest.txt

Exit status is 0 when the tree matches and 1 otherwise.
