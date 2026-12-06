# isracard/cli.py
from __future__ import annotations
import argparse
import json
from pathlib import Path
from dotenv import load_dotenv
from .config import load_config_from_env
from .pipeline import run

def load_env_files() -> None:
    root_env = Path.cwd() / ".env"
    package_env = Path(__file__).resolve().parent / ".env"
    if root_env.exists():
        load_dotenv(root_env)
    if package_env.exists():
        load_dotenv(package_env, override=False)


def main():
    load_env_files()
    ap = argparse.ArgumentParser()
    ap.add_argument("--month", default=None)
    ap.add_argument("--last4", default=None)
    ap.add_argument("--base-dir", default="isracart")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    cfg = load_config_from_env()
    res = run(cfg=cfg, base_dir=Path(args.base_dir), month_mm_yy=args.month, last4=args.last4)

    if args.json:
        print(json.dumps({
            "pdf_path": str(res.pdf_path),
            "csv_path": str(res.csv_path),
            "rows": res.rows,
            "month": res.month,
            "last4": res.last4,
        }, ensure_ascii=False))
    else:
        print(str(res.csv_path))

if __name__ == "__main__":
    main()
