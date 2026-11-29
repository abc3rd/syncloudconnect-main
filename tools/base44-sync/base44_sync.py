#!/usr/bin/env python3
"""
base44_sync.py — Base44 workspace catalog + entity exporter.

Auth: Personal Access Token via env var BASE44_PAT (Authorization: Bearer <PAT>).
Never hardcode the token. Read-only PAT is enough for everything here.

Usage:
  export BASE44_PAT="b44_pat_..."

  # Full workspace app catalog (includes apps inside folders) -> JSON + CSV
  python3 base44_sync.py apps

  # Dump one entity's records from one app
  python3 base44_sync.py entity --app-id <APP_ID> --entity InventoryCount

  # Call a backend function in an app (needs a full-access PAT)
  python3 base44_sync.py fn --app-id <APP_ID> --function ucpCompiler --payload '{"k":"v"}'

Output lands in ./base44_export/ as JSON + CSV. Endpoint shapes are
validated against live responses; if Base44 changes a shape this script
fails loudly instead of guessing.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE_URL = os.environ.get("BASE44_BASE_URL", "https://app.base44.com/api")
OUT_DIR = Path("base44_export")


def token() -> str:
    t = os.environ.get("BASE44_PAT", "").strip()
    if not t:
        sys.exit("BASE44_PAT env var is not set. Generate a read-only PAT in "
                 "Base44 workspace Settings -> Secrets -> Personal access tokens.")
    return t


def request(method: str, path: str, params: dict | None = None,
            body: dict | None = None, retries: int = 3):
    url = f"{BASE_URL}{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token()}")
    req.add_header("Content-Type", "application/json")
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read().decode()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                sys.exit(f"Auth failed ({e.code}). Check PAT scope/validity. "
                         f"Body: {e.read().decode()[:500]}")
            if e.code == 429 or e.code >= 500:
                wait = 2 ** attempt
                print(f"  HTTP {e.code}, retrying in {wait}s...", file=sys.stderr)
                time.sleep(wait)
                continue
            sys.exit(f"HTTP {e.code} on {url}: {e.read().decode()[:500]}")
        except urllib.error.URLError as e:
            wait = 2 ** attempt
            print(f"  Transport error ({e.reason}), retrying in {wait}s...",
                  file=sys.stderr)
            time.sleep(wait)
    sys.exit(f"Failed after {retries} attempts: {url}")


def normalize_list(payload, key_hints=("apps", "data", "items", "results")):
    """Accept a bare array or a wrapped object; fail loudly on unknown shapes."""
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for k in key_hints:
            if isinstance(payload.get(k), list):
                return payload[k]
    raise SystemExit(
        "Unrecognized response shape. Top-level keys: "
        f"{list(payload) if isinstance(payload, dict) else type(payload)}. "
        "Paste this at the operator and adjust normalize_list().")


def cmd_apps(args):
    # filter_mode=all_apps_workspace pulls apps inside folders too.
    params = {"filter_mode": "all_apps_workspace", "limit": args.limit}
    payload = request("GET", "/apps", params=params)
    apps = normalize_list(payload)

    # Dedupe by id, keep first occurrence.
    seen, rows = set(), []
    for a in apps:
        aid = a.get("id") or a.get("_id")
        if aid in seen:
            continue
        seen.add(aid)
        rows.append({
            "id": aid,
            "name": a.get("name", ""),
            "slug": a.get("slug", ""),
            "created_at": a.get("created_at") or a.get("createdAt", ""),
            "updated_at": a.get("updated_at") or a.get("updatedAt", ""),
            "owner": (a.get("owner") or {}).get("email", "")
                     if isinstance(a.get("owner"), dict) else a.get("owner", ""),
            "folder_id": a.get("folder_id") or a.get("folderId", ""),
        })
    rows.sort(key=lambda r: (r["name"] or "").lower())

    OUT_DIR.mkdir(exist_ok=True)
    (OUT_DIR / "workspace_apps.json").write_text(
        json.dumps(rows, indent=2, ensure_ascii=False))
    with open(OUT_DIR / "workspace_apps.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else
                           ["id", "name", "slug", "created_at",
                            "updated_at", "owner", "folder_id"])
        w.writeheader()
        w.writerows(rows)

    print(f"Total workspace apps: {len(rows)}")
    for r in rows:
        print(f"- {r['name']}  [{r['id']}]")
    print(f"\nWrote {OUT_DIR}/workspace_apps.json and workspace_apps.csv")


def cmd_entity(args):
    payload = request("GET", f"/apps/{args.app_id}/entities/{args.entity}")
    records = normalize_list(payload, key_hints=("records", "data", "items",
                                                 "results"))
    OUT_DIR.mkdir(exist_ok=True)
    out = OUT_DIR / f"{args.app_id}_{args.entity}.json"
    out.write_text(json.dumps(records, indent=2, ensure_ascii=False))
    print(f"{len(records)} records -> {out}")


def cmd_fn(args):
    body = json.loads(args.payload) if args.payload else {}
    payload = request("POST",
                      f"/apps/{args.app_id}/functions/{args.function}",
                      body=body)
    OUT_DIR.mkdir(exist_ok=True)
    out = OUT_DIR / f"{args.app_id}_fn_{args.function}.json"
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False))
    print(f"Function response -> {out}")


def main():
    p = argparse.ArgumentParser(description="Base44 workspace sync")
    sub = p.add_subparsers(dest="cmd", required=True)

    pa = sub.add_parser("apps", help="Export full workspace app catalog")
    pa.add_argument("--limit", type=int, default=1000)
    pa.set_defaults(run=cmd_apps)

    pe = sub.add_parser("entity", help="Dump one entity from one app")
    pe.add_argument("--app-id", required=True)
    pe.add_argument("--entity", required=True)
    pe.set_defaults(run=cmd_entity)

    pf = sub.add_parser("fn", help="Call an app backend function")
    pf.add_argument("--app-id", required=True)
    pf.add_argument("--function", required=True)
    pf.add_argument("--payload", default="{}")
    pf.set_defaults(run=cmd_fn)

    args = p.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
