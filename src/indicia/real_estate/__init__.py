"""Módulo de mercado imobiliário do INDICIA (dados de anúncios informados pelo usuário + IPCA)."""
from .deflation import deflate
from .indicators import market_indicators
from .ingestion import ingest_listings
from .models import hedonic, municipal_trend
from .panel import build_panel
from .report import build_real_estate_report
from .schema import validate_listings
from .scenarios import growth_scenarios
from .sensitivity import growth_sensitivity
from .b3 import fetch_ifix, parse_b3_monthly
from .bcb import fetch_sgs, parse_sgs_monthly
from .catalog import comparable_window, real_estate_series_catalog, write_series_catalog
from .pilot_report import build_pilot_report, render_pilot_markdown, write_pilot_report
from .pilot import run_h2_city_heterogeneity, run_h5_ifix, run_pilot
from .series import merge_monthly, read_monthly_csv
from .sources import fetch_ipca, parse_ipca

__all__ = ["deflate", "market_indicators", "ingest_listings", "hedonic", "municipal_trend", "build_panel",
           "build_real_estate_report", "validate_listings", "growth_scenarios", "growth_sensitivity",
           "fetch_ipca", "parse_ipca", "fetch_sgs", "fetch_ifix", "parse_b3_monthly", "parse_sgs_monthly", "run_pilot", "build_pilot_report", "render_pilot_markdown", "write_pilot_report", "run_h5_ifix", "run_h2_city_heterogeneity", "comparable_window",
           "real_estate_series_catalog", "write_series_catalog", "merge_monthly",
           "read_monthly_csv"]
