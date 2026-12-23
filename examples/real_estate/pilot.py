"""Piloto: juros, crédito e preços residenciais. Uso: python pilot.py preco.csv [--offline] [--cache PASTA]."""
import argparse
import json
from pathlib import Path

from indicia.real_estate import fetch_sgs, read_monthly_csv, run_pilot
from indicia.real_estate.sources import fetch_ipca
from indicia.sources import DataStore

parser = argparse.ArgumentParser()
parser.add_argument("price_csv")
parser.add_argument("--offline", action="store_true")
parser.add_argument("--cache", default="artifacts/real-estate-cache")
args = parser.parse_args()
store = DataStore(args.cache, offline=args.offline)
ipca, _ = fetch_ipca(store)
selic, _ = fetch_sgs("selic_monthly", store)
credit, _ = fetch_sgs("housing_credit_balance", store)
out = run_pilot(read_monthly_csv(args.price_csv), ipca, selic, credit)
Path("artifacts").mkdir(exist_ok=True)
Path("artifacts/real_estate_pilot.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(out["summary"], ensure_ascii=False, indent=2))
