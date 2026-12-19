"""
src/reporting/excel.py
------------------------

Crypto Portfolio Dashboard builder  (pandas + openpyxl)

Rules this workbook follows
  * Only RAW inputs are hardcoded (quantity, avg price, current price, timestamp - blue cells on
    'Holdings') plus dropdown option lists / thresholds (blue, on 'Calc' and 'Data & Notes').
  * Every KPI, category total, rank, data-quality check and data flag is an Excel formula.
  * The Dashboard is driven by 5 dropdowns (category, performance, rank metric, top N, price shock).
"""

import json
import logging
from copy import copy
from datetime import datetime, timezone, timedelta
from pathlib import Path

import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.chart import BarChart, DoughnutChart, Reference
from openpyxl.chart.data_source import StrData, StrRef, StrVal
from openpyxl.chart.label import DataLabelList
from openpyxl.chart.text import Text
from openpyxl.chart.title import Title
from openpyxl.formatting.rule import DataBarRule, FormulaRule, IconSetRule
from openpyxl.styles import Alignment, Border, Font, Side
from openpyxl.utils.cell import range_boundaries
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation

from src.core.config import PipelineConfig
from src.utils.excel_utils import *

log = logging.getLogger(__name__)


def load_holdings(path):
    df = pd.DataFrame(json.loads(Path(path).read_text(encoding="utf-8")))
    exists = "current_price_usd" in df.columns
    if not exists:
        log.error(
            "Your watchlist holdings MUST contain 'current_price_usd' column. It can be found in merged_df or enriched_df."
        )
        raise ValueError(
            "Your watchlist holdings dataframe MUST contain 'current_price_usd column!"
        )
    df["ticker"] = df["ticker"].str.upper()
    for col in ["quantity_held", "avg_purchase_price_usd", "current_price_usd"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["last_updated"] = pd.to_datetime(df["last_updated"], utc=True, errors="coerce")
    df["_val"] = df["quantity_held"] * df["current_price_usd"]
    df = df.sort_values("_val", ascending=False, na_position="last").reset_index(
        drop=True
    )
    return df


def update_portfolio(excel_path: Path, holding_json: str, config: PipelineConfig):
    wb = load_workbook(excel_path)
    sheetname = "Holdings"
    if sheetname not in wb.sheetnames:
        log.error("WorkSheet: 'Holdings' not found - rebuild the porfolio tracker")
        raise FileNotFoundError("WorkSheet: 'Holdings' not found")
    holding_ws = wb[sheetname]

    # get the target columns ["Quantity", "Avg Purchase Price (USD)", "Current Price (USD)"]
    log.info("Updating %s ...", sheetname)
    target_headers = [
        "Quantity",
        "Avg Purchase Price (USD)",
        "Current Price (USD)",
        "Price Last Updated (UTC)",
    ]
    header_row = 4
    start_row = header_row + 1

    def normalize(text):
        if text is None:
            return ""
        return " ".join(str(text).split())

    headers = {
        normalize(cell.value): cell.column
        for cell in holding_ws[header_row]
        if normalize(cell.value) in target_headers
    }
    missing = set(target_headers) - set(headers.keys())
    if missing:
        raise ValueError(f"Missing expected columns in row {header_row}: {missing}")

    target_df_cols = [
        config.columns.quantity,
        config.columns.avg_purchase,
        config.columns.current_price_usd,
        config.columns.last_updated,
    ]
    df = pd.DataFrame(json.loads(Path(holding_json).read_text(encoding="utf-8"))).copy()
    df = df[target_df_cols].rename(
        columns=dict(zip(target_df_cols, target_headers)), errors="raise"
    )

    for col_name in target_headers:
        col_index = headers[col_name]
        if not col_index:
            continue
        end_row = start_row + len(df) - 1
        col_cells = next(
            holding_ws.iter_cols(
                min_col=col_index, max_col=col_index, min_row=start_row, max_row=end_row
            )
        )

        # pair each Excel cell with the corresponding
        for cell, new_value in zip(col_cells, df[col_name]):
            cell.value = new_value
    count = 0
    count += 1
    out_path = config.final_dir / f"{excel_path.stem}_0{count}.xlsx"
    wb.save(out_path)
    return out_path


def build_portfolio_excel(df, out_path) -> Path:
    df = load_holdings(df)
    wb = Workbook()
    es = wb.active
    assert es is not None
    es.title = "Executive Summary"
    db = wb.create_sheet("Dashboard")
    hs = wb.create_sheet("Holdings")
    st = wb.create_sheet("Summary Tables")
    dn = wb.create_sheet("Data & Notes")
    ca = wb.create_sheet("Calc")
    for ws, c_ in [
        (es, C["navy"]),
        (db, C["blue"]),
        (hs, C["teal"]),
        (st, C["gold"]),
        (dn, C["grey"]),
        (ca, "BBBBBB"),
    ]:
        ws.sheet_properties.tabColor = c_

    n = len(df)
    F1, L1 = 5, 4 + n  # first / last data row (Holdings & Calc mirror each other)
    TOT = L1 + 1
    cats = (
        df.groupby("category", sort=False)["category"].first().index.tolist()
    )  # order of first appearance
    nc = len(cats)
    as_of = df["last_updated"].max()
    nigeria_tz = timezone(timedelta(hours=1))
    nigeria_time = as_of.astimezone(nigeria_tz)
    as_of_txt = nigeria_time.strftime("%d %b %Y %H:%M") if pd.notna(as_of) else "n/a"

    def H(c_):
        return f"Holdings!${c_}${F1}:${c_}${L1}"

    def K(c_):
        return f"Calc!${c_}${F1}:${c_}${L1}"

    # named controls (Dashboard)
    for nm, ref in [
        ("Sel_Category", "$D$5"),
        ("Sel_Perf", "$I$5"),
        ("Sel_Metric", "$D$6"),
        ("Sel_TopN", "$I$6"),
        ("Sel_Shock", "$D$7"),
    ]:
        wb.defined_names[nm] = DefinedName(nm, attr_text=f"Dashboard!{ref}")

    # ============================================================ HOLDINGS
    ws = hs
    ws.sheet_view.showGridLines = False
    banner(ws, "A1:N2", "Holdings Detail")
    put(
        ws,
        "A3",
        f"Market snapshot {as_of_txt} UTC+1 (WAT) . Blue = raw input from the holdings file; black = formula. "
        "Everything else in the workbook is calculated from this sheet.",
        f(9, False, C["grey"], italic=True),
    )
    heads = [
        "Coin ID",
        "Ticker",
        "Category",
        "Quantity",
        "Avg Purchase\nPrice (USD)",
        "Current\nPrice (USD)",
        "Position\nValue (USD)",
        "Cost Basis\n(USD)",
        "Unrealized\nP/L (USD)",
        "Unrealized\nP/L %",
        "Allocation\n%",
        "Data Status",
        "Price Last\nUpdated (UTC)",
        "Cost (P/L-\nmatched)",
    ]
    for i, h in enumerate(heads, 1):
        th(ws, f"{col(i)}4", h)
    ws.row_dimensions[4].height = 34
    for k, (_, r) in enumerate(df.iterrows()):
        x = F1 + k
        z = C["light"] if k % 2 else C["white"]
        inputs = {
            "A": r["coin_id"],
            "B": r["ticker"],
            "C": r["category"],
            "D": r["quantity_held"],
            "E": None
            if pd.isna(r["avg_purchase_price_usd"])
            else r["avg_purchase_price_usd"],
            "F": None if pd.isna(r["current_price_usd"]) else r["current_price_usd"],
            "M": None
            if pd.isna(r["last_updated"])
            else r["last_updated"].tz_convert(None).to_pydatetime(),
        }
        for c_, v in inputs.items():
            put(
                ws,
                f"{c_}{x}",
                v,
                f(10, c_ == "B", C["text"] if c_ in "ABC" else C["input_blue"]),
                z,
                border=BOX,
                align=Alignment(horizontal="left" if c_ in "ABC" else "right"),
            )
        ws[f"D{x}"].number_format = FMT_QTY
        ws[f"E{x}"].number_format = FMT_PRICE
        ws[f"F{x}"].number_format = FMT_PRICE
        ws[f"M{x}"].number_format = "yyyy-mm-dd hh:mm"
        forms = {
            "G": (f'=IF(ISNUMBER(F{x}),D{x}*F{x},"")', FMT_USD2),
            "H": (f'=IF(ISNUMBER(E{x}),D{x}*E{x},"")', FMT_USD2),
            "I": (f'=IF(AND(ISNUMBER(G{x}),ISNUMBER(H{x})),G{x}-H{x},"")', FMT_USD2),
            "J": (f'=IF(ISNUMBER(I{x}),IF(H{x}>0,I{x}/H{x},""),"")', FMT_PCT),
            "K": (
                f'=IF(ISNUMBER(G{x}),IF(SUM($G${F1}:$G${L1})>0,G{x}/SUM($G${F1}:$G${L1}),0),"")',
                FMT_PCT,
            ),
            "L": (
                f'=IF(NOT(ISNUMBER(F{x})),"No price",IF(D{x}=0,"Zero quantity",IF(NOT(ISNUMBER(E{x})),"No cost basis","OK")))',
                None,
            ),
            "N": (f'=IF(ISNUMBER(I{x}),H{x},"")', FMT_USD2),
        }
        for c_, (fx, fm) in forms.items():
            put(
                ws,
                f"{c_}{x}",
                fx,
                f(10),
                z,
                fmt=fm,
                border=BOX,
                align=Alignment(horizontal="center" if c_ == "L" else "right"),
            )
    put(ws, f"A{TOT}", "TOTAL", f(10, True, C["white"]), C["navy"])
    paint(ws, f"A{TOT}:N{TOT}", bg=C["navy"])
    for c_, fx, fm in [
        ("G", f"=SUM(G{F1}:G{L1})", FMT_USD2),
        ("H", f"=SUM(H{F1}:H{L1})", FMT_USD2),
        ("I", f"=SUM(I{F1}:I{L1})", FMT_USD2),
        ("J", f"=IFERROR(SUM(I{F1}:I{L1})/SUM(N{F1}:N{L1}),0)", FMT_PCT),
        ("K", f"=SUM(K{F1}:K{L1})", FMT_PCT),
        ("N", f"=SUM(N{F1}:N{L1})", FMT_USD2),
    ]:
        put(
            ws,
            f"{c_}{TOT}",
            fx,
            f(10, True, C["white"]),
            C["navy"],
            fmt=fm,
            align=Alignment(horizontal="right"),
        )
    put(
        ws,
        f"A{TOT + 2}",
        "Total P/L % = total P/L / matched cost (column N): cost of positions that have BOTH a price and "
        "a cost basis. Total cost basis in H also includes unpriced holdings.",
        f(9, False, C["grey"], italic=True),
    )
    pl_colors(ws, f"I{F1}:I{L1}", f"I{F1}")
    pl_colors(ws, f"J{F1}:J{L1}", f"J{F1}")
    ws.conditional_formatting.add(
        f"L{F1}:L{L1}",
        FormulaRule(
            formula=[f'$L{F1}<>"OK"'],
            fill=fill(C["amber"]),
            font=Font(name=FONT, color="7A5B00", bold=True),
        ),
    )
    ws.conditional_formatting.add(
        f"K{F1}:K{L1}",
        DataBarRule(
            start_type="num",
            start_value=0,
            end_type="num",
            end_value=1,
            color=C["blue"],
        ),
    )
    widths(
        ws,
        {
            "A": 16,
            "B": 9,
            "C": 12,
            "D": 13,
            "E": 15,
            "F": 15,
            "G": 15,
            "H": 14,
            "I": 14,
            "J": 12,
            "K": 12,
            "L": 15,
            "M": 18,
            "N": 14,
        },
    )
    ws.freeze_panes = "C5"
    ws.auto_filter.ref = f"A4:N{L1}"

    # ============================================================ CALC (hidden helper sheet)
    ws = ca
    banner(
        ws,
        "A1:L2",
        "Calc - helper formulas for the Dashboard (do not edit; unhide via right-click on a tab)",
    )
    heads = [
        "Ticker",
        "In view\n(1/0)",
        "Value\nin view",
        "P/L in\nview",
        "Matched\ncost",
        "Matched\nvalue",
        "P/L % in\nview",
        "P/L $ in\nview",
        "Rank\nmetric",
        "Rank",
        "Flag\nseq",
        "Category\nseq",
    ]
    for i, h in enumerate(heads, 1):
        th(ws, f"{col(i)}4", h, C["grey"])
    ws.row_dimensions[4].height = 30
    for r in range(F1, L1 + 1):
        g, i_, j_, k_, c_ = (
            f"Holdings!G{r}",
            f"Holdings!I{r}",
            f"Holdings!J{r}",
            f"Holdings!K{r}",
            f"Holdings!C{r}",
        )
        pairs = {
            "A": f"=Holdings!B{r}",
            "B": (
                f'=IF(AND(ISNUMBER({g}),OR(Sel_Category="All",{c_}=Sel_Category),OR(Sel_Perf="All",'
                f'AND(Sel_Perf="Gainers only",IF(ISNUMBER({i_}),{i_},0)>0),'
                f'AND(Sel_Perf="Losers only",IF(ISNUMBER({i_}),{i_},0)<0))),1,0)'
            ),
            "C": f"=IF(B{r}=1,{g},0)",
            "D": f"=IF(AND(B{r}=1,ISNUMBER({i_})),{i_},0)",
            "E": f"=IF(AND(B{r}=1,ISNUMBER({i_})),Holdings!H{r},0)",
            "F": f"=IF(AND(B{r}=1,ISNUMBER({i_})),{g},0)",
            "G": f'=IF(AND(B{r}=1,ISNUMBER({j_})),{j_},"")',
            "H": f'=IF(AND(B{r}=1,ISNUMBER({i_})),{i_},"")',
            "I": (
                f'=IF(B{r}=1,IF(ISNUMBER(CHOOSE($AF$5,{g},{i_},{j_},{k_})),CHOOSE($AF$5,{g},{i_},{j_},{k_}),""),"")'
            ),
            "J": f'=IF(ISNUMBER(I{r}),RANK(I{r},$I${F1}:$I${L1},0)+COUNTIF($I${F1}:I{r},I{r})-1,"")',
            "K": f'=IF(Holdings!L{r}<>"OK",COUNTIF(Holdings!$L${F1}:L{r},"<>OK"),"")',
            "L": f'=IF(COUNTIF(Holdings!$C${F1}:C{r},{c_})=1,MAX($L$4:L{r - 1})+1,"")',
        }
        for c2, fx in pairs.items():
            put(ws, f"{c2}{r}", fx, f(9, color=C["grey"]), border=BOX)
    # ranked table (N..X): the Dashboard explorer + charts read this
    rh = [
        "k",
        "Row",
        "Ticker",
        "Category",
        "Value",
        "P/L $",
        "P/L %",
        "Alloc %",
        "Chart\nmetric",
        "Gain",
        "Loss",
    ]
    for i, h in enumerate(rh):
        th(ws, f"{col(14 + i)}4", h, C["grey"])
    for r in range(F1, L1 + 1):
        pick = lambda c_: f'=IF($O{r}="","",INDEX({H(c_)},$O{r}))'  # noqa: B023
        rows = {
            "N": f"=ROWS($N${F1}:N{r})",
            "O": f'=IF(N{r}<=Sel_TopN,IFERROR(MATCH(N{r},$J${F1}:$J${L1},0),""),"")',
            "P": pick("B"),
            "Q": pick("C"),
            "R": pick("G"),
            "S": pick("I"),
            "T": pick("J"),
            "U": pick("K"),
            "V": f'=IF($O{r}="","",IF(ISNUMBER(INDEX($I${F1}:$I${L1},$O{r})),INDEX($I${F1}:$I${L1},$O{r})*$AF$6,""))',
            "W": f"=IF(ISNUMBER(S{r}),MAX(S{r},0),0)",
            "X": f"=IF(ISNUMBER(S{r}),MIN(S{r},0),0)",
        }
        for c2, fx in rows.items():
            put(ws, f"{c2}{r}", fx, f(9, color=C["grey"]), border=BOX)
    # dropdown lists (Z..AD) - blue = option lists you may edit
    for c2, h in zip(
        ["Z", "AA", "AB", "AC", "AD"],
        ["Category list", "Performance", "Rank by", "Top N", "Price shock"],
    ):
        th(ws, f"{c2}4", h, C["grey"])
    put(ws, "Z5", "All", f(9, color=C["input_blue"]), border=BOX)
    for k in range(nc):
        put(
            ws,
            f"Z{6 + k}",
            f"='Summary Tables'!A{21 + k}",
            f(9, color=C["grey"]),
            border=BOX,
        )
    for k, v in enumerate(["All", "Gainers only", "Losers only"]):
        put(ws, f"AA{5 + k}", v, f(9, color=C["input_blue"]), border=BOX)
    metrics = [
        "Position Value (USD)",
        "Unrealized P/L (USD)",
        "Unrealized P/L (%)",
        "Allocation (%)",
    ]
    for k, v in enumerate(metrics):
        put(ws, f"AB{5 + k}", v, f(9, color=C["input_blue"]), border=BOX)
    topn = list(range(3, n + 1))
    for k, v in enumerate(topn):
        put(ws, f"AC{5 + k}", v, f(9, color=C["input_blue"]), border=BOX)
    shocks = [-0.5, -0.3, -0.2, -0.1, 0, 0.1, 0.2, 0.3, 0.5]
    for k, v in enumerate(shocks):
        put(ws, f"AD{5 + k}", v, f(9, color=C["input_blue"]), fmt=FMT_SHOCK, border=BOX)
    # control helpers
    th(ws, "AE4", "Control helper", C["grey"])
    put(ws, "AE5", "Metric index")
    put(ws, "AF5", "=MATCH(Sel_Metric,$AB$5:$AB$8,0)")
    put(ws, "AE6", "Chart scale")
    put(ws, "AF6", "=IF(OR(AF5=3,AF5=4),100,1)")
    put(ws, "AE7", "Chart title")
    put(
        ws,
        "AF7",
        '="Top "&Sel_TopN&" by "&Sel_Metric&" | "&Sel_Category&" | "&Sel_Perf',
    )
    put(ws, "AE8", "Doughnut title")
    put(ws, "AF8", '="Value mix by category | "&Sel_Perf')
    # category view table (AH..AJ)
    for c2, h in zip(
        ["AH", "AI", "AJ"], ["Category", "Value in view", "Scenario value"]
    ):
        th(ws, f"{c2}4", h, C["grey"])
    for k in range(nc):
        r = F1 + k
        put(
            ws,
            f"AH{r}",
            f"='Summary Tables'!A{21 + k}",
            f(9, color=C["grey"]),
            border=BOX,
        )
        put(
            ws,
            f"AI{r}",
            f'=IF(AH{r}="","",SUMIFS($C${F1}:$C${L1},{H("C")},AH{r}))',
            f(9, color=C["grey"]),
            border=BOX,
        )
        put(
            ws,
            f"AJ{r}",
            f'=IF(AI{r}="","",AI{r}*(1+Sel_Shock))',
            f(9, color=C["grey"]),
            border=BOX,
        )
    widths(ws, {c_: 12 for c_ in [col(i) for i in range(1, 37)]})
    ws.sheet_state = "hidden"

    # ============================================================ SUMMARY TABLES  (your kpi + category_summary)
    ws = st
    ws.sheet_view.showGridLines = False
    banner(ws, "A1:I2", "Summary Tables - KPIs and Category Summary (all formulas)")
    put(
        ws,
        "A3",
        "Same structure as your kpi dict and category_summary list, now calculated from the Holdings sheet.",
        f(9, False, C["grey"], italic=True),
    )
    section(ws, "A4:I4", "kpi")
    th(ws, "A5", "key")
    th(ws, "B5", "value")
    ws.merge_cells("C5:I5")
    th(ws, "C5", "definition")
    kp = [
        (
            "total_value_usd",
            f"=SUM({H('G')})",
            FMT_USD2,
            "Sum of position values (quantity x current price) for holdings that have a price.",
        ),
        (
            "total_pl_usd",
            f"=SUM({H('I')})",
            FMT_USD2,
            "Sum of unrealized P/L for holdings with both a price and a cost basis.",
        ),
        (
            "total_pl_pct",
            f"=IFERROR(SUM({H('I')})/SUM({H('N')}),0)",
            '0.00%;(0.00%);"-"',
            "total_pl_usd / cost basis of the holdings that have a P/L (matched cost).",
        ),
        (
            "best_performer",
            f"=INDEX({H('A')},MATCH(MAX({H('J')}),{H('J')},0))",
            None,
            "coin_id with the highest unrealized P/L %.",
        ),
        (
            "worst_performer",
            f"=INDEX({H('A')},MATCH(MIN({H('J')}),{H('J')},0))",
            None,
            "coin_id with the lowest unrealized P/L %.",
        ),
        (
            "holdings_valued",
            f"=COUNT({H('G')})",
            "0",
            "Holdings that have a current price (zero-quantity holdings count).",
        ),
        (
            "holdings_total",
            f"=COUNTA({H('A')})",
            "0",
            "All holdings tracked, priced or not.",
        ),
        (
            "best_performer_usd",
            f"=INDEX({H('A')},MATCH(MAX({H('I')}),{H('I')},0))",
            None,
            "coin_id with the largest unrealized $ gain.",
        ),
        (
            "worst_performer_usd",
            f"=INDEX({H('A')},MATCH(MIN({H('I')}),{H('I')},0))",
            None,
            "coin_id with the largest unrealized $ loss.",
        ),
        (
            "matched_cost_usd",
            f"=SUM({H('N')})",
            FMT_USD2,
            "Cost basis of holdings that have a P/L; the denominator of total_pl_pct.",
        ),
        (
            "holdings_flagged",
            f'=COUNTIF({H("L")},"<>OK")',
            "0",
            "Holdings whose Data Status is not OK (see Data & Notes).",
        ),
    ]
    for k, (key, fx, fm, d) in enumerate(kp):
        x = 6 + k
        z = C["light"] if k % 2 else C["white"]
        put(ws, f"A{x}", key, f(10, True), z, border=BOX)
        put(
            ws,
            f"B{x}",
            fx,
            f(10, True, C["navy"]),
            z,
            fmt=fm,
            border=BOX,
            align=Alignment(horizontal="right"),
        )
        ws.merge_cells(f"C{x}:I{x}")
        put(
            ws,
            f"C{x}",
            d,
            f(9, color=C["grey"]),
            z,
            border=BOX,
            align=Alignment(indent=1),
        )
        paint(ws, f"C{x}:I{x}", bg=z, border=BOX)
    pl_colors(ws, "B7:B8", "B7")
    KPI = {key: f"'Summary Tables'!$B${6 + k}" for k, (key, *_) in enumerate(kp)}
    section(ws, "A19:I19", "category_summary")
    ch = [
        "category",
        "Total_Value",
        "Total_PL",
        "Number_of_Holdings",
        "Value_rank",
        "Cost_Matched",
        "PL_pct",
        "Allocation_pct",
        "Holdings_tracked",
    ]
    for i, h in enumerate(ch):
        th(ws, f"{col(i + 1)}20", h)
    ws.row_dimensions[20].height = 30
    CF_, CL_ = 21, 20 + nc
    CT_ = CL_ + 1
    for k in range(nc):
        x = CF_ + k
        z = C["light"] if k % 2 else C["white"]
        cells = {
            "A": (
                f'=IFERROR(INDEX({H("C")},MATCH(ROWS($A${CF_}:A{x}),{K("L")},0)),"")',
                None,
            ),
            "B": (f'=IF($A{x}="","",SUMIFS({H("G")},{H("C")},$A{x}))', FMT_USD2),
            "C": (f'=IF($A{x}="","",SUMIFS({H("I")},{H("C")},$A{x}))', FMT_USD2),
            "D": (f'=IF($A{x}="","",COUNTIFS({H("C")},$A{x},{H("G")},">=0"))', "0"),
            "E": (f'=IF($A{x}="","",RANK(B{x},$B${CF_}:$B${CL_}))', "0"),
            "F": (f'=IF($A{x}="","",SUMIFS({H("N")},{H("C")},$A{x}))', FMT_USD2),
            "G": (f'=IF($A{x}="","",IF(F{x}>0,C{x}/F{x},""))', FMT_PCT),
            "H": (f'=IF($A{x}="","",IF($B${CT_}>0,B{x}/$B${CT_},0))', FMT_PCT),
            "I": (f'=IF($A{x}="","",COUNTIFS({H("C")},$A{x}))', "0"),
        }
        for c_, (fx, fm) in cells.items():
            put(
                ws,
                f"{c_}{x}",
                fx,
                f(10, c_ == "A"),
                z,
                fmt=fm,
                border=BOX,
                align=Alignment(horizontal="left" if c_ == "A" else "right"),
            )
    put(ws, f"A{CT_}", "TOTAL", f(10, True, C["white"]), C["navy"])
    paint(ws, f"A{CT_}:I{CT_}", bg=C["navy"])
    for c_, fm in [
        ("B", FMT_USD2),
        ("C", FMT_USD2),
        ("D", "0"),
        ("F", FMT_USD2),
        ("H", FMT_PCT),
        ("I", "0"),
    ]:
        put(
            ws,
            f"{c_}{CT_}",
            f"=SUM({c_}{CF_}:{c_}{CL_})",
            f(10, True, C["white"]),
            C["navy"],
            fmt=fm,
            align=Alignment(horizontal="right"),
        )
    put(
        ws,
        f"G{CT_}",
        f'=IF(F{CT_}>0,C{CT_}/F{CT_},"")',
        f(10, True, C["white"]),
        C["navy"],
        fmt=FMT_PCT,
        align=Alignment(horizontal="right"),
    )
    pl_colors(ws, f"C{CF_}:C{CL_}", f"C{CF_}")
    pl_colors(ws, f"G{CF_}:G{CL_}", f"G{CF_}")
    widths(
        ws,
        {
            "A": 24,
            "B": 16,
            "C": 16,
            "D": 19,
            "E": 12,
            "F": 15,
            "G": 11,
            "H": 15,
            "I": 17,
        },
    )

    # ============================================================ DATA & NOTES
    ws = dn
    ws.sheet_view.showGridLines = False
    widths(ws, {"A": 2, "B": 34, "C": 30, "D": 14, "E": 12, "F": 62})
    banner(
        ws,
        "B1:F2",
        "Data Notes - Quality Checks, Data Flags, Data Dictionary & Methodology",
    )

    # ---- 1. quality checks
    section(ws, "B4:F4", "1. Data quality checks (live formulas - 0 exceptions = PASS)")
    put(ws, "B5", "Stale-price threshold (hours behind latest timestamp):", f(10, True))
    put(
        ws,
        "D5",
        24,
        f(10, True, C["input_blue"]),
        C["input_bg"],
        border=BOX,
        align=Alignment(horizontal="center"),
    )
    put(ws, "E5", "<- input", f(9, False, C["grey"], italic=True))
    for c_, h in zip(
        "BCDEF", ["Check", "Rule", "Exceptions", "Status", "Impact if not zero"]
    ):
        th(ws, f"{c_}6", h)
    cat_rng = f"'Summary Tables'!$A${CF_}:$A${CL_}"
    checks = [
        (
            "Holdings loaded",
            "At least one holdings row",
            f"=IF(COUNTA({H('A')})=0,1,0)",
            "FAIL",
            "Workbook is empty.",
        ),
        (
            "Duplicate coin IDs",
            "coin_id unique",
            f"=SUMPRODUCT(--(COUNTIF({H('A')},{H('A')})>1))",
            "FAIL",
            "Double-counted positions.",
        ),
        (
            "Missing category",
            "Every holding has a category",
            f'=COUNTA({H("A")})-COUNTIF({H("C")},"?*")',
            "WARN",
            "Holding drops out of category views.",
        ),
        (
            "Missing / non-numeric quantity",
            "quantity_held is a number",
            f"=COUNTA({H('A')})-COUNT({H('D')})",
            "FAIL",
            "Value cannot be computed.",
        ),
        (
            "Negative quantity",
            "quantity_held >= 0",
            f'=COUNTIF({H("D")},"<0")',
            "FAIL",
            "Short positions are not supported by the maths.",
        ),
        (
            "Missing current price",
            "current_price_usd present",
            f"=COUNTA({H('A')})-COUNT({H('F')})",
            "WARN",
            "Holding excluded from value, allocation and P/L.",
        ),
        (
            "Non-positive price",
            "current_price_usd > 0",
            f'=COUNTIF({H("F")},"<=0")',
            "FAIL",
            "Value / P/L unreliable.",
        ),
        (
            "Missing avg purchase price",
            "avg_purchase_price_usd present",
            f"=COUNTA({H('A')})-COUNT({H('E')})",
            "WARN",
            "Value counted but P/L excluded.",
        ),
        (
            "Zero-quantity positions",
            "quantity_held > 0",
            f"=COUNTIF({H('D')},0)",
            "INFO",
            "Closed positions add noise, no value.",
        ),
        (
            "Missing price timestamp",
            "last_updated present",
            f"=COUNTA({H('A')})-COUNT({H('M')})",
            "WARN",
            "Cannot judge price freshness.",
        ),
        (
            "Stale prices",
            "Timestamp within threshold of latest",
            f'=COUNTIF({H("M")},"<"&(MAX({H("M")})-$D$5/24))',
            "WARN",
            "Some prices are older than the rest.",
        ),
        (
            "Allocation sums to 100%",
            "ABS(SUM(allocation) - 1) <= 0.01%",
            f"=IF(ABS(SUM({H('K')})-1)>0.0001,1,0)",
            "FAIL",
            "Allocation base is wrong.",
        ),
        (
            "Category table capacity",
            "Distinct categories <= table rows",
            f"=MAX(0,MAX({K('L')})-ROWS({cat_rng}))",
            "FAIL",
            "New category missing from summary: re-run the script.",
        ),
        (
            "Summary value = holdings value",
            "SUM(category Total_Value) = total_value_usd",
            f"=IF(ABS({KPI['total_value_usd']}-SUM('Summary Tables'!$B${CF_}:$B${CL_}))>0.01,1,0)",
            "FAIL",
            "Category roll-up leaks value.",
        ),
        (
            "Summary P/L = holdings P/L",
            "SUM(category Total_PL) = total_pl_usd",
            f"=IF(ABS({KPI['total_pl_usd']}-SUM('Summary Tables'!$C${CF_}:$C${CL_}))>0.01,1,0)",
            "FAIL",
            "Category roll-up leaks P/L.",
        ),
        (
            "Summary holdings count",
            "SUM(Number_of_Holdings) = holdings_valued",
            f"=IF({KPI['holdings_valued']}<>SUM('Summary Tables'!$D${CF_}:$D${CL_}),1,0)",
            "FAIL",
            "Count mismatch between KPI and categories.",
        ),
    ]
    DQ1 = 7
    for k, (nm, rule, fx, sev, imp) in enumerate(checks):
        x = DQ1 + k
        z = C["light"] if k % 2 else C["white"]
        put(ws, f"B{x}", nm, f(10, True), z, border=BOX)
        put(
            ws,
            f"C{x}",
            rule,
            f(9, color=C["grey"]),
            z,
            border=BOX,
            align=Alignment(wrap_text=True, vertical="center"),
        )
        put(
            ws,
            f"D{x}",
            fx,
            f(10),
            z,
            fmt="0",
            border=BOX,
            align=Alignment(horizontal="center"),
        )
        put(
            ws,
            f"E{x}",
            f'=IF(D{x}=0,"PASS","{sev}")',
            f(10, True),
            z,
            border=BOX,
            align=Alignment(horizontal="center"),
        )
        put(ws, f"F{x}", imp, f(9, color=C["grey"]), z, border=BOX)
        ws.row_dimensions[x].height = 26
    DQL = DQ1 + len(checks) - 1
    for txt, clr in [
        ("PASS", C["green"]),
        ("FAIL", C["red"]),
        ("WARN", "B7791F"),
        ("INFO", C["blue"]),
    ]:
        ws.conditional_formatting.add(
            f"E{DQ1}:E{DQL}",
            FormulaRule(
                formula=[f'$E{DQ1}="{txt}"'], font=Font(name=FONT, bold=True, color=clr)
            ),
        )
    put(ws, f"B{DQL + 1}", "Checks passed", f(10, True, C["white"]), C["navy"])
    ws.merge_cells(f"C{DQL + 1}:F{DQL + 1}")
    put(
        ws,
        f"C{DQL + 1}",
        f'=COUNTIF(E{DQ1}:E{DQL},"PASS")&" of "&ROWS(E{DQ1}:E{DQL})&" checks passed | "&COUNTIF(E{DQ1}:E{DQL},"FAIL")&" fail, "&COUNTIF(E{DQ1}:E{DQL},"WARN")&" warn, "&COUNTIF(E{DQ1}:E{DQL},"INFO")&" info"',
        f(10, True, C["white"]),
        C["navy"],
        align=Alignment(indent=1),
    )
    paint(ws, f"C{DQL + 1}:F{DQL + 1}", bg=C["navy"])
    DQ_STATUS = f"'Data & Notes'!$E${DQ1}:$E${DQL}"
    DQ_SUMMARY = f"'Data & Notes'!$C${DQL + 1}"

    # ---- 2. data flags
    x = DQL + 3
    section(
        ws,
        f"B{x}:F{x}",
        "2. Data flag issues (live: lists only the holdings that need attention)",
    )
    x += 1
    for c_, h in zip(
        "BCDEF",
        ["Ticker / coin_id", "Issue", "Category", "Status", "Impact -> suggested fix"],
    ):
        th(ws, f"{c_}{x}", h)
    FL1 = x + 1
    for k in range(n):
        r = FL1 + k
        m = f"MATCH(ROWS($B${FL1}:B{r}),{K('K')},0)"
        ix = lambda c_: f'IFERROR(INDEX({H(c_)},{m}),"")'  # noqa: B023
        st_ = f"$E{r}"
        put(
            ws,
            f"B{r}",
            f'=IF({ix("B")}="","",{ix("B")}&" / "&{ix("A")})',
            f(10, True),
            border=BOX,
        )
        put(
            ws,
            f"C{r}",
            (
                f'=IF({st_}="","",IF({st_}="No price","No current price: coin_id may be wrong or the price fetch failed",'
                f'IF({st_}="Zero quantity","Quantity is zero (closed position)",'
                f'IF({st_}="No cost basis","No average purchase price: cost basis unknown",""))))'
            ),
            f(9),
            border=BOX,
            align=Alignment(wrap_text=True, vertical="center"),
        )
        put(ws, f"D{r}", f"={ix('C')}", f(10), border=BOX)
        put(
            ws,
            f"E{r}",
            f"={ix('L')}",
            f(10, True),
            border=BOX,
            align=Alignment(horizontal="center"),
        )
        put(
            ws,
            f"F{r}",
            (
                f'=IF({st_}="","",IF({st_}="No price","Excluded from value, allocation and P/L -> verify the coin_id and re-fetch the price",'
                f'IF({st_}="Zero quantity","No value or P/L -> remove from the list or confirm it was sold",'
                f'IF({st_}="No cost basis","Value counted, P/L excluded -> add the average purchase price on Holdings",""))))'
            ),
            f(9),
            border=BOX,
            align=Alignment(wrap_text=True, vertical="center"),
        )
        ws.row_dimensions[r].height = 26
    FLL = FL1 + n - 1
    ws.conditional_formatting.add(
        f"B{FL1}:F{FLL}", FormulaRule(formula=[f'$E{FL1}<>""'], fill=fill(C["amber"]))
    )
    put(
        ws,
        f"B{FLL + 1}",
        f'=IF(COUNTIF({H("L")},"<>OK")=0,"No data flags: all holdings have a price, a quantity > 0 and a cost basis.",COUNTIF({H("L")},"<>OK")&" of "&COUNTA({H("A")})&" holdings flagged.")',
        f(9, True, C["grey"], italic=True),
    )

    # ---- 3. data dictionary
    x = FLL + 3
    section(ws, f"B{x}:F{x}", "3. Data dictionary")
    x += 1
    for c_, h in zip(
        "BCDEF", ["Field", "Sheet", "Type", "Origin", "Definition / logic"]
    ):
        th(ws, f"{c_}{x}", h)
    dd = [
        (
            "coin_id",
            "Holdings",
            "Text",
            "Input",
            "Unique market-data identifier of the coin.",
        ),
        ("ticker", "Holdings", "Text", "Input", "Trading symbol, upper-cased."),
        (
            "category",
            "Holdings",
            "Text",
            "Input",
            "Asset category (Layer 1, Payments, Oracle, Meme...).",
        ),
        (
            "quantity_held",
            "Holdings",
            "Number",
            "Input",
            "Units owned. Zero = closed position.",
        ),
        (
            "avg_purchase_price_usd",
            "Holdings",
            "USD",
            "Input",
            "Average price paid per unit. Blank = unknown cost basis.",
        ),
        (
            "current_price_usd",
            "Holdings",
            "USD",
            "Input",
            "Latest market price per unit. Blank = price not fetched.",
        ),
        (
            "last_updated",
            "Holdings",
            "Datetime (UTC)",
            "Input",
            "Timestamp of the price snapshot.",
        ),
        (
            "current_position_value_usd",
            "Holdings G",
            "USD",
            "Formula",
            "quantity_held x current_price_usd.",
        ),
        (
            "cost_basis_usd",
            "Holdings H",
            "USD",
            "Formula",
            "quantity_held x avg_purchase_price_usd.",
        ),
        (
            "unrealized_pl_usd",
            "Holdings I",
            "USD",
            "Formula",
            "Position value - cost basis; only if both exist.",
        ),
        (
            "unrealized_pl_pct",
            "Holdings J",
            "%",
            "Formula",
            "Unrealized P/L / cost basis.",
        ),
        (
            "allocation_pct",
            "Holdings K",
            "%",
            "Formula",
            "Position value / total value of priced holdings.",
        ),
        (
            "Data Status",
            "Holdings L",
            "Text",
            "Formula",
            "No price > Zero quantity > No cost basis > OK (in that priority).",
        ),
        (
            "Cost (P/L-matched)",
            "Holdings N",
            "USD",
            "Formula",
            "Cost basis of holdings that have a P/L; denominator for portfolio P/L %.",
        ),
        (
            "total_value_usd ... holdings_total",
            "Summary Tables",
            "Mixed",
            "Formula",
            "KPI block; definitions are beside each key.",
        ),
        (
            "category ... Value_rank",
            "Summary Tables",
            "Mixed",
            "Formula",
            "Category roll-up (SUMIFS / COUNTIFS) and RANK by Total_Value.",
        ),
        (
            "Number_of_Holdings",
            "Summary Tables",
            "Count",
            "Formula",
            "Holdings in the category that have a price.",
        ),
        (
            "Sel_Category / Sel_Perf / Sel_Metric / Sel_TopN / Sel_Shock",
            "Dashboard",
            "Dropdown",
            "Input",
            "Named dashboard controls; every tile, chart and table responds.",
        ),
        (
            "In view",
            "Calc B",
            "1/0",
            "Formula",
            "1 if a priced holding matches the category and performance filters.",
        ),
        (
            "Price shock",
            "Dashboard",
            "%",
            "Input",
            "Uniform % move applied to every in-view price in the scenario tiles and chart.",
        ),
        (
            "Calc sheet",
            "Calc",
            "Helper",
            "Formula",
            "Hidden helper formulas, ranked table and dropdown lists. Do not edit.",
        ),
    ]
    DD1 = x + 1
    for k, row in enumerate(dd):
        r = DD1 + k
        z = C["light"] if k % 2 else C["white"]
        for c_, v in zip("BCDEF", row):
            put(
                ws,
                f"{c_}{r}",
                v,
                f(9, c_ == "B"),
                z,
                border=BOX,
                align=Alignment(wrap_text=True, vertical="center"),
            )
        ws.row_dimensions[r].height = 26 if len(row[0]) > 34 or len(row[4]) > 70 else 16
    x = DD1 + len(dd) + 1

    # ---- 4. methodology
    section(ws, f"B{x}:F{x}", "4. Methodology & assumptions")
    notes = [
        "Source: holdings JSON (quantities, average purchase prices, current prices, price timestamp). Only these are hardcoded.",
        "P/L and P/L % exist only for holdings with BOTH a price and a cost basis. Portfolio P/L % divides by their cost (matched cost).",
        "Allocation % = position value / total value of priced holdings.",
        "Best / worst performer use % return; best / worst performer USD use $ P/L.",
        "Dashboard price shock applies the same % move to every in-view holding; it is a what-if, not a forecast.",
        "Colour code: blue text = input, black = formula, grey = helper. Dropdown option lists live on the hidden Calc sheet.",
        "To refresh: edit the blue cells on Holdings or re-run portfolio_report.py with a new JSON. Not investment advice.",
    ]
    for k, t in enumerate(notes):
        r = x + 1 + k
        ws.merge_cells(f"B{r}:F{r}")
        put(
            ws,
            f"B{r}",
            "- " + t,
            f(10),
            align=Alignment(wrap_text=True, vertical="center", indent=1),
        )
        ws.row_dimensions[r].height = 28 if len(t) > 105 else 16

    # ============================================================ DASHBOARD
    ws = db
    ws.sheet_view.showGridLines = False
    widths(ws, {"A": 2, **{col(i): 13 for i in range(2, 14)}})
    banner(ws, "B1:M2", "Crypto Portfolio Dashboard - Interactive")
    ws.row_dimensions[1].height = 22
    ws.row_dimensions[2].height = 22
    put(
        ws,
        "B3",
        f'="Market snapshot: {as_of_txt} UTC+1 (WAT)  |  View: "&Sel_Category&" / "&Sel_Perf&"  |  Price shock: "&TEXT(Sel_Shock,"+0%;-0%;0%")',
        f(9, False, C["grey"], italic=True),
    )
    paint(ws, "B4:M8", bg=C["light"])
    put(
        ws,
        "B4",
        "CONTROL PANEL - change the yellow cells; tiles, charts and the explorer table update instantly",
        f(9, True, C["navy"]),
        C["light"],
    )

    def control(lab_rng, val_rng, label, value, dv_formula):
        ws.merge_cells(lab_rng)
        ws.merge_cells(val_rng)
        put(
            ws,
            lab_rng.split(":")[0],
            label,
            f(10, True, C["navy"]),
            C["light"],
            align=Alignment(horizontal="right", vertical="center", indent=1),
        )
        a = val_rng.split(":")[0]
        put(
            ws,
            a,
            value,
            f(11, True, C["input_blue"]),
            C["input_bg"],
            align=Alignment(horizontal="center", vertical="center"),
            border=BOX,
        )
        min_col, min_row, max_col, max_row = range_boundaries(val_rng)
        for row in ws.iter_rows(
            min_row=min_row,
            max_row=max_row,
            min_col=min_col,
            max_col=max_col,
        ):
            for c_ in row:
                c_.border = BOX
                c_.fill = fill(C["input_bg"])
        dv = DataValidation(
            type="list",
            formula1=dv_formula,
            allow_blank=False,
            showErrorMessage=True,
            errorTitle="Invalid choice",
            error="Pick a value from the drop-down list",
        )
        ws.add_data_validation(dv)
        dv.add(a)

    control("B5:C5", "D5:E5", "Category:", "All", f"=Calc!$Z$5:$Z${5 + nc}")
    control("G5:H5", "I5:J5", "Performance:", "All", "=Calc!$AA$5:$AA$7")
    control("B6:C6", "D6:E6", "Rank by:", metrics[0], "=Calc!$AB$5:$AB$8")
    control(
        "G6:H6",
        "I6:J6",
        "Top N holdings:",
        min(8, n),
        f"=Calc!$AC$5:$AC${4 + len(topn)}",
    )
    control("B7:C7", "D7:E7", "Price shock:", 0, f"=Calc!$AD$5:$AD${4 + len(shocks)}")
    ws["D7"].number_format = FMT_SHOCK
    ws.merge_cells("G7:M7")
    put(
        ws,
        "G7",
        "Tip: pick 'Losers only' + a category to see where the damage is; use Price shock for what-if.",
        f(9, False, C["grey"], italic=True),
        C["light"],
        align=Alignment(indent=1, vertical="center"),
    )

    def tile(c0, top, label, vf, sf, fmt=None, plc=False):
        c1, c2 = c0, col(ord(c0) - 64 + 2)
        ws.merge_cells(f"{c1}{top}:{c2}{top}")
        ws.merge_cells(f"{c1}{top + 1}:{c2}{top + 2}")
        ws.merge_cells(f"{c1}{top + 3}:{c2}{top + 3}")
        paint(ws, f"{c1}{top}:{c2}{top + 3}", bg=C["white"])
        for rr in range(top, top + 4):
            for cc in range(ord(c1), ord(c2) + 1):
                ws[f"{chr(cc)}{rr}"].border = Border(
                    left=Side(style="thin", color=C["mid"]) if cc == ord(c1) else None,
                    right=Side(style="thin", color=C["mid"]) if cc == ord(c2) else None,
                    top=Side(style="thick", color=C["blue"]) if rr == top else None,
                    bottom=Side(style="thin", color=C["mid"])
                    if rr == top + 3
                    else None,
                )
        put(
            ws,
            f"{c1}{top}",
            label,
            f(9, True, C["grey"]),
            C["white"],
            align=Alignment(horizontal="center", vertical="center"),
            border=copy(ws[f"{c1}{top}"].border),
        )
        put(
            ws,
            f"{c1}{top + 1}",
            vf,
            f(20, True, C["navy"]),
            C["white"],
            fmt=fmt,
            align=Alignment(horizontal="center", vertical="center"),
            border=copy(ws[f"{c1}{top + 1}"].border),
        )
        put(
            ws,
            f"{c1}{top + 3}",
            sf,
            f(9, False, C["grey"], italic=True),
            C["white"],
            align=Alignment(horizontal="center", vertical="center"),
            border=copy(ws[f"{c1}{top + 3}"].border),
        )
        if plc:
            pl_colors(ws, f"{c1}{top + 1}", f"${c1}${top + 1}")

    SV, SD, SE, SF_ = (f"SUM({K(c_)})" for c_ in "CDEF")
    G_, H_ = K("G"), K("H")
    tile(
        "B",
        10,
        "TOTAL VALUE (IN VIEW)",
        f"={SV}",
        f'="Share of portfolio: "&TEXT(IFERROR({SV}/SUM({H("G")}),0),"0.0%")',
        FMT_USD0,
    )
    tile(
        "E",
        10,
        "UNREALIZED P/L (USD)",
        f"={SD}",
        f'="On matched cost of "&TEXT({SE},"$#,##0")',
        FMT_USD0,
        True,
    )
    tile(
        "H",
        10,
        "UNREALIZED P/L %",
        f"=IFERROR({SD}/{SE},0)",
        "Return on cost basis",
        FMT_PCT,
        True,
    )
    tile(
        "K",
        10,
        "HOLDINGS IN VIEW",
        f"=SUM({K('B')})",
        f'="of "&COUNT({H("G")})&" priced holdings"',
        "0",
    )
    tile(
        "B",
        15,
        "BEST PERFORMER (%)",
        f'=IF(COUNT({G_})=0,"n/a",INDEX({K("A")},MATCH(MAX({G_}),{G_},0)))',
        f'=IF(COUNT({G_})=0,"",TEXT(MAX({G_}),"+0.0%;-0.0%"))',
    )
    tile(
        "E",
        15,
        "WORST PERFORMER (%)",
        f'=IF(COUNT({G_})=0,"n/a",INDEX({K("A")},MATCH(MIN({G_}),{G_},0)))',
        f'=IF(COUNT({G_})=0,"",TEXT(MIN({G_}),"+0.0%;-0.0%"))',
    )
    tile(
        "H",
        15,
        "LARGEST $ GAIN",
        f'=IF(COUNT({H_})=0,"n/a",IF(MAX({H_})>0,INDEX({K("A")},MATCH(MAX({H_}),{H_},0)),"n/a"))',
        f'=IF(COUNT({H_})=0,"",IF(MAX({H_})>0,TEXT(MAX({H_}),"+$#,##0;-$#,##0"),""))',
    )
    tile(
        "K",
        15,
        "LARGEST $ LOSS",
        f'=IF(COUNT({H_})=0,"n/a",IF(MIN({H_})<0,INDEX({K("A")},MATCH(MIN({H_}),{H_},0)),"n/a"))',
        f'=IF(COUNT({H_})=0,"",IF(MIN({H_})<0,TEXT(MIN({H_}),"+$#,##0;-$#,##0"),""))',
    )
    tile(
        "B",
        20,
        "SCENARIO VALUE",
        f"={SV}*(1+Sel_Shock)",
        '="After a "&TEXT(Sel_Shock,"+0%;-0%;0%")&" price move"',
        FMT_USD0,
    )
    tile(
        "E",
        20,
        "VALUE CHANGE (USD)",
        f"={SV}*Sel_Shock",
        "vs current value in view",
        FMT_USD0,
        True,
    )
    tile(
        "H",
        20,
        "SCENARIO P/L (USD)",
        f"={SF_}*(1+Sel_Shock)-{SE}",
        "Unrealized, matched cost",
        FMT_USD0,
        True,
    )
    tile(
        "K",
        20,
        "SCENARIO P/L %",
        f"=IFERROR(({SF_}*(1+Sel_Shock)-{SE})/{SE},0)",
        "Return on cost basis",
        FMT_PCT,
        True,
    )
    for r_ in (11, 12, 16, 17, 21, 22):
        ws.row_dimensions[r_].height = 18

    section(ws, "B25:M25", "Charts (all respond to the control panel)")

    def style(c_, w=15.5, h=8.5):
        c_.roundedCorners = False
        c_.visible_cells_only = False
        c_.width, c_.height = w, h
        if c_.legend is not None:
            c_.legend.overlay = False

    def cell_title(ref, cached):
        # title linked to a cell (dynamic); cached text is shown until the app recalculates
        cache = StrData(ptCount=1, pt=[StrVal(idx=0, v=cached)])
        return Title(tx=Text(strRef=StrRef(f=ref, strCache=cache)), overlay=False)

    # 1 top-N bar by selected metric
    b1 = BarChart()
    b1.type = "bar"
    b1.grouping = "clustered"
    b1.add_data(
        Reference(ca, min_col=22, min_row=F1 - 1, max_row=L1), titles_from_data=True
    )
    b1.set_categories(Reference(ca, min_col=16, min_row=F1, max_row=L1))
    b1.series[0].graphicalProperties.solidFill = C["blue"]
    b1.x_axis.scaling.orientation = "maxMin"
    b1.x_axis.delete = False
    b1.y_axis.delete = False
    b1.title = cell_title(
        "Calc!$AF$7", f"Top {min(8, n)} by Position Value (USD) | All | All"
    )
    b1.legend = None
    b1.dataLabels = DataLabelList()
    b1.dataLabels.showVal = True
    b1.dataLabels.numFmt = "#,##0.0"
    for a in ("showCatName", "showSerName", "showLegendKey", "showPercent"):
        setattr(b1.dataLabels, a, False)
    style(b1)
    ws.add_chart(b1, "B26")
    # 2 doughnut
    d1 = DoughnutChart()
    d1.holeSize = 55
    d1.add_data(
        Reference(ca, min_col=35, min_row=F1 - 1, max_row=4 + nc), titles_from_data=True
    )
    d1.set_categories(Reference(ca, min_col=34, min_row=F1, max_row=4 + nc))
    data_point_type = __import__(
        "openpyxl.chart.series", fromlist=["DataPoint"]
    ).DataPoint
    for i in range(nc):
        pt = data_point_type(idx=i)
        pt.graphicalProperties.solidFill = CAT_COLORS[i % len(CAT_COLORS)]
        d1.series[0].dPt.append(pt)
    d1.dataLabels = DataLabelList()
    d1.dataLabels.showPercent = True
    for a in ("showVal", "showCatName", "showSerName", "showLegendKey"):
        setattr(d1.dataLabels, a, False)
    d1.title = cell_title("Calc!$AF$8", "Value mix by category | All")
    if d1.legend is not None:
        d1.legend.position = "b"
    style(d1)
    ws.add_chart(d1, "H26")
    # 3 gain / loss of ranked holdings
    b2 = BarChart()
    b2.type = "col"
    b2.grouping = "stacked"
    b2.overlap = 100
    b2.add_data(
        Reference(ca, min_col=23, max_col=24, min_row=F1 - 1, max_row=L1),
        titles_from_data=True,
    )
    b2.set_categories(Reference(ca, min_col=16, min_row=F1, max_row=L1))
    b2.series[0].graphicalProperties.solidFill = C["green"]
    b2.series[1].graphicalProperties.solidFill = C["red"]
    b2.y_axis.numFmt = "$#,##0"
    b2.x_axis.tickLblPos = "low"
    b2.x_axis.delete = False
    b2.y_axis.delete = False
    b2.title = "Unrealized P/L of the ranked holdings (USD)"
    if b2.legend is not None:
        b2.legend.position = "b"
    style(b2)
    ws.add_chart(b2, "B44")
    # 4 scenario by category
    b3 = BarChart()
    b3.type = "col"
    b3.grouping = "clustered"
    b3.add_data(
        Reference(ca, min_col=35, max_col=36, min_row=F1 - 1, max_row=4 + nc),
        titles_from_data=True,
    )
    b3.set_categories(Reference(ca, min_col=34, min_row=F1, max_row=4 + nc))
    b3.series[0].graphicalProperties.solidFill = C["navy"]
    b3.series[1].graphicalProperties.solidFill = C["teal"]
    b3.y_axis.numFmt = "$#,##0"
    b3.x_axis.delete = False
    b3.y_axis.delete = False
    b3.title = "Current vs scenario value by category (USD)"
    if b3.legend is not None:
        b3.legend.position = "b"
    style(b3)
    ws.add_chart(b3, "H44")

    # explorer table
    section(
        ws,
        "B62:M62",
        "Holdings explorer (ranked by the selected metric, respects every filter)",
    )
    heads = [
        ("B", "C", "Rank"),
        ("C", "D", "Ticker"),
        ("D", "F", "Category"),
        ("G", "H", "Value (USD)"),
        ("I", "J", "P/L (USD)"),
        ("K", "K", "P/L %"),
        ("L", "M", "Allocation %"),
    ]
    # use single-column layout (simpler, no merges): B rank, C ticker, D:E category, F value, G P/L$, H P/L%, I alloc
    for c_, h in zip(
        "BCDFGHI",
        [
            "Rank",
            "Ticker",
            "Category",
            "Value (USD)",
            "P/L (USD)",
            "P/L %",
            "Allocation %",
        ],
    ):
        th(ws, f"{c_}63", h)
    ws.merge_cells("D63:E63")
    for k in range(n):
        r = 64 + k
        src = F1 + k
        z = C["light"] if k % 2 else C["white"]
        ws.merge_cells(f"D{r}:E{r}")
        spec = [
            ("B", f'=IF(Calc!$O{src}="","",Calc!$N{src})', "0", "center"),
            ("C", f"=Calc!P{src}", None, "left"),
            ("D", f"=Calc!Q{src}", None, "left"),
            ("F", f"=Calc!R{src}", FMT_USD0, "right"),
            ("G", f"=Calc!S{src}", FMT_USD0, "right"),
            ("H", f"=Calc!T{src}", FMT_PCT, "right"),
            ("I", f"=Calc!U{src}", FMT_PCT, "right"),
        ]
        for c_, fx, fm, al in spec:
            put(
                ws,
                f"{c_}{r}",
                fx,
                f(10, c_ == "C"),
                z,
                fmt=fm,
                border=BOX,
                align=Alignment(horizontal=al),
            )
        ws[f"E{r}"].border = BOX
    EX1, EXL = 64, 63 + n
    pl_colors(ws, f"G{EX1}:H{EXL}", f"G{EX1}")
    ws.conditional_formatting.add(
        f"F{EX1}:F{EXL}",
        DataBarRule(start_type="num", start_value=0, end_type="max", color=C["blue"]),
    )
    ws.conditional_formatting.add(
        f"I{EX1}:I{EXL}",
        DataBarRule(
            start_type="num",
            start_value=0,
            end_type="num",
            end_value=1,
            color=C["teal"],
        ),
    )
    ws.conditional_formatting.add(
        f"H{EX1}:H{EXL}",
        IconSetRule("3Arrows", "num", [-9, -0.00001, 0.00001], showValue=None),
    )
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    assert ws.sheet_properties.pageSetUpPr is not None
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.freeze_panes = "A9"

    # ============================================================ EXECUTIVE SUMMARY
    ws = es
    ws.sheet_view.showGridLines = False
    widths(ws, {"A": 2, "B": 30, "C": 17, "D": 15, "E": 14, "F": 14, "G": 14, "H": 14})
    banner(ws, "B1:H2", "Executive Summary - Crypto Portfolio")
    ws.row_dimensions[1].height = 22
    ws.row_dimensions[2].height = 22
    put(
        ws,
        "B3",
        f"Market snapshot: {as_of_txt} UTC+1 (WAT)   |   All figures are live formulas from the Holdings sheet",
        f(9, False, C["grey"], italic=True),
    )
    section(ws, "B5:H5", "Headline KPIs")
    tick = lambda key: f"INDEX({H('B')},MATCH({KPI[key]},{H('A')},0))"
    kk = [
        (
            "Total portfolio value",
            f"={KPI['total_value_usd']}",
            FMT_USD0,
            f'="Across "&{KPI["holdings_valued"]}&" priced holdings"',
        ),
        (
            "Unrealized P/L (USD)",
            f"={KPI['total_pl_usd']}",
            FMT_USD0,
            f'="Positions with price and cost basis: "&COUNT({H("I")})',
        ),
        (
            "Unrealized P/L (%)",
            f"={KPI['total_pl_pct']}",
            FMT_PCT,
            f'="Return on matched cost basis of "&TEXT({KPI["matched_cost_usd"]},"$#,##0")',
        ),
        (
            "Priced positions",
            f"={KPI['holdings_valued']}",
            "0",
            f'="of "&{KPI["holdings_total"]}&" tracked; "&{KPI["holdings_flagged"]}&" flagged for data issues"',
        ),
        (
            "Best performer (% return)",
            f"={tick('best_performer')}",
            None,
            f'=TEXT(MAX({H("J")}),"+0.0%;-0.0%")&" vs cost basis"',
        ),
        (
            "Worst performer (% return)",
            f"={tick('worst_performer')}",
            None,
            f'=TEXT(MIN({H("J")}),"+0.0%;-0.0%")&" vs cost basis"',
        ),
        (
            "Largest $ gain",
            f"={tick('best_performer_usd')}",
            None,
            f'=TEXT(MAX({H("I")}),"+$#,##0;-$#,##0")',
        ),
        (
            "Largest $ loss",
            f"={tick('worst_performer_usd')}",
            None,
            f'=TEXT(MIN({H("I")}),"+$#,##0;-$#,##0")',
        ),
        (
            "Top holding",
            f"=INDEX({H('B')},MATCH(MAX({H('G')}),{H('G')},0))",
            None,
            f'=TEXT(MAX({H("K")}),"0.0%")&" of portfolio value"',
        ),
        (
            "Data health",
            f'=COUNTIF({DQ_STATUS},"PASS")&"/"&ROWS({DQ_STATUS})',
            None,
            f"={DQ_SUMMARY}",
        ),
    ]
    for k, (lab, fx, fm, ctx) in enumerate(kk):
        x = 6 + k
        z = C["light"] if k % 2 else C["white"]
        put(ws, f"B{x}", lab, f(10, True), z, border=BOX)
        put(
            ws,
            f"C{x}",
            fx,
            f(11, True, C["navy"]),
            z,
            fmt=fm,
            border=BOX,
            align=Alignment(horizontal="right"),
        )
        ws.merge_cells(f"D{x}:H{x}")
        put(ws, f"D{x}", ctx, f(10, False, C["grey"]), z, align=Alignment(indent=1))
        paint(ws, f"D{x}:H{x}", bg=z, border=BOX)
    pl_colors(ws, "C7:C8", "C7")
    r0 = 6 + len(kk) + 1
    section(ws, f"B{r0}:H{r0}", "Key insights (auto-generated from the data)")
    ST_A = f"'Summary Tables'!$A${CF_}:$A${CL_}"
    ST_E = f"'Summary Tables'!$E${CF_}:$E${CL_}"
    ST_H = f"'Summary Tables'!$H${CF_}:$H${CL_}"
    ins = [
        '="1. Portfolio is valued at "&TEXT(C6,"$#,##0")&" with unrealized P/L of "&TEXT(C7,"$#,##0;-$#,##0")&" ("&TEXT(C8,"0.0%;-0.0%")&" on matched cost basis)."',
        f'="2. Concentration: "&C14&" is "&TEXT(LARGE({H("K")},1),"0.0%")&" of value and the top 3 positions are "&TEXT(LARGE({H("K")},1)+LARGE({H("K")},2)+LARGE({H("K")},3),"0.0%")&". "&INDEX({ST_A},MATCH(1,{ST_E},0))&" is the largest category at "&TEXT(INDEX({ST_H},MATCH(1,{ST_E},0)),"0.0%")&"."',
        f'="3. "&COUNTIF({H("I")},"<0")&" of "&COUNT({H("I")})&" positions with a cost basis are below cost. Best: "&C10&" ("&TEXT(MAX({H("J")}),"+0.0%;-0.0%")&"); worst: "&C11&" ("&TEXT(MIN({H("J")}),"+0.0%;-0.0%")&"). Largest $ drag: "&C13&" ("&TEXT(MIN({H("I")}),"$#,##0;-$#,##0")&")."',
        f'="4. Data health: "&{DQ_SUMMARY}&". "&{KPI["holdings_flagged"]}&" holdings are flagged - see Data & Notes."',
    ]
    for k, fx in enumerate(ins):
        x = r0 + 1 + k
        ws.merge_cells(f"B{x}:H{x}")
        put(
            ws,
            f"B{x}",
            fx,
            f(10),
            C["white"],
            align=Alignment(wrap_text=True, vertical="center", indent=1),
        )
        paint(ws, f"B{x}:H{x}", bg=C["white"], border=Border(bottom=thin))
        ws.row_dimensions[x].height = 34
    r1 = r0 + len(ins) + 2
    section(ws, f"B{r1}:H{r1}", "Category breakdown")
    for i, h in enumerate(
        [
            "Category",
            "Total Value (USD)",
            "Total P/L (USD)",
            "P/L %",
            "Holdings",
            "Allocation %",
            "Rank",
        ]
    ):
        th(ws, f"{col(2 + i)}{r1 + 1}", h)
    ws.row_dimensions[r1 + 1].height = 28
    for k in range(nc):
        x = r1 + 2 + k
        s = CF_ + k
        z = C["light"] if k % 2 else C["white"]
        for c_, srcc, fm, al in [
            ("B", "A", None, "left"),
            ("C", "B", FMT_USD0, "right"),
            ("D", "C", FMT_USD0, "right"),
            ("E", "G", FMT_PCT, "right"),
            ("F", "D", "0", "center"),
            ("G", "H", FMT_PCT, "right"),
            ("H", "E", "0", "center"),
        ]:
            put(
                ws,
                f"{c_}{x}",
                f"='Summary Tables'!{srcc}{s}",
                f(10, c_ == "B"),
                z,
                fmt=fm,
                border=BOX,
                align=Alignment(horizontal=al),
            )
    pl_colors(ws, f"D{r1 + 2}:E{r1 + 1 + nc}", f"D{r1 + 2}")
    x = r1 + 2 + nc
    put(ws, f"B{x}", "TOTAL", f(10, True, C["white"]), C["navy"])
    for c_, srcc, fm in [
        ("C", "B", FMT_USD0),
        ("D", "C", FMT_USD0),
        ("E", "G", FMT_PCT),
        ("F", "D", "0"),
        ("G", "H", FMT_PCT),
    ]:
        put(
            ws,
            f"{c_}{x}",
            f"='Summary Tables'!{srcc}{CT_}",
            f(10, True, C["white"]),
            C["navy"],
            fmt=fm,
            align=Alignment(horizontal="right"),
        )
    paint(ws, f"H{x}:H{x}", bg=C["navy"])
    put(
        ws,
        f"B{x + 2}",
        "Not investment advice. Figures are unrealized and based on the market snapshot above.",
        f(8, False, C["grey"], italic=True),
    )
    ws.page_setup.orientation = "portrait"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 1
    assert ws.sheet_properties.pageSetUpPr is not None
    ws.sheet_properties.pageSetUpPr.fitToPage = True

    wb.save(out_path)
    return out_path
