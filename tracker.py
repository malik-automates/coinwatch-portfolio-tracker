from src.core.config import PipelineConfig
from src.core.models import QualityReport
from src.extract import extract
from src.load.loader import build_excel, push_to_sheet, save_dataset
from src.transform.calculator import compute_portfolio_kpis
from src.transform.cleaner import clean_portfolio
from src.transform.enrich import merge_all_sources
from src.transform.transformer import (
    flatten_coin_details,
    flatten_market_data,
    transform,
)

config = PipelineConfig()
report = QualityReport()

raw = extract(config, report)

result = transform(raw, report, config)

dataset = save_dataset(
    result.merged_df, "coinwatch_portfolio_tracker", config, "559026"
)["dataset"]

holding_xlsx = build_excel(dataset, config, "559026")

sheet_url = push_to_sheet(
    config, holding_xlsx, config.gsheets.credential, config.gsheets.sheet_id
)

print(sheet_url)
