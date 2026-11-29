# base44-sync

Live Base44 workspace tooling. PAT auth, no dependencies beyond Python 3.9+ stdlib.

## Setup

1. Base44 workspace → **Settings → Secrets → Personal access tokens → Create access token**
2. Scope: **Read-only** (full access only needed for `fn` calls that mutate)
3. `export BASE44_PAT="<token>"` — never commit the token; `.gitignore`d exports only

## Commands

```bash
# Full workspace app catalog, apps inside folders included -> base44_export/
python3 base44_sync.py apps

# Dump one entity from one app
python3 base44_sync.py entity --app-id <APP_ID> --entity InventoryCount

# Call a backend function
python3 base44_sync.py fn --app-id <APP_ID> --function ucpCompiler --payload '{"k":"v"}'
```

## Notes

- `apps` uses `filter_mode=all_apps_workspace` so foldered apps are counted.
- Results dedupe by app id and sort by name.
- Output: `base44_export/workspace_apps.json` + `.csv`.
- Endpoint shapes fail loudly if Base44 changes them — adjust `normalize_list()` from the error output.
- Revoke the PAT after one-off audits.
