from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

# --------------------------------------------------------------------------- #
# 0. Config
# --------------------------------------------------------------------------- #
FONT = "Arial"
C = dict(  # noqa: C408
    navy="1F3864",
    blue="2E75B6",
    teal="2A9D8F",
    gold="E9C46A",
    grey="7F8C9A",
    light="F2F5F9",
    mid="D9E1EC",
    white="FFFFFF",
    text="1F2937",
    green="1E7B34",
    red="C0392B",
    amber="FFF3CD",
    input_blue="0000FF",
    input_bg="FFFBE6",
)
CAT_COLORS = [
    C["navy"],
    C["blue"],
    C["teal"],
    C["gold"],
    C["grey"],
    "9B5DE5",
    "F15BB5",
    "00BBF9",
]
thin = Side(style="thin", color=C["mid"])
BOX = Border(left=thin, right=thin, top=thin, bottom=thin)
BOTTOM = Border(bottom=Side(style="medium", color=C["navy"]))
FMT_USD0 = '$#,##0;($#,##0);"-"'
FMT_USD2 = '$#,##0.00;($#,##0.00);"-"'
FMT_PRICE = "$#,##0.00####"
FMT_PCT = '0.0%;(0.0%);"-"'
FMT_QTY = "#,##0.########"
FMT_SHOCK = "+0%;-0%;0%"


def f(size=10, bold=False, color=C["text"], italic=False):
    return Font(name=FONT, size=size, bold=bold, color=color, italic=italic)


def fill(h):
    return PatternFill("solid", start_color=h, end_color=h)


def put(ws, ref, value=None, font=None, bg=None, fmt=None, align=None, border=None):
    c = ws[ref]
    if value is not None:
        c.value = value
    c.font = font or f()
    if bg:
        c.fill = fill(bg)
    if fmt:
        c.number_format = fmt
    if align:
        c.alignment = align
    if border:
        c.border = border
    return c


def paint(ws, rng, bg=None, border=None):
    for row in ws[rng]:
        for c in row:
            if bg:
                c.fill = fill(bg)
            if border:
                c.border = border


def banner(ws, rng, text):
    first = rng.split(":")[0]
    ws.merge_cells(rng)
    paint(ws, rng, bg=C["navy"])
    put(
        ws,
        first,
        text,
        f(18, True, C["white"]),
        C["navy"],
        align=Alignment(horizontal="left", vertical="center", indent=1),
    )


def section(ws, rng, text):
    first = rng.split(":")[0]
    ws.merge_cells(rng)
    paint(ws, rng, bg=C["light"], border=BOTTOM)
    put(
        ws,
        first,
        text,
        f(11, True, C["navy"]),
        C["light"],
        align=Alignment(vertical="center", indent=1),
        border=BOTTOM,
    )


def th(ws, ref, text, bg=None):
    put(
        ws,
        ref,
        text,
        f(10, True, C["white"]),
        bg or C["navy"],
        align=Alignment(horizontal="center", vertical="center", wrap_text=True),
        border=BOX,
    )


def widths(ws, m):
    for k, v in m.items():
        ws.column_dimensions[k].width = v


def pl_colors(ws, rng, first):
    ws.conditional_formatting.add(
        rng,
        FormulaRule(
            formula=[f"AND(ISNUMBER({first}),{first}>0)"],
            font=Font(name=FONT, color=C["green"], bold=True),
        ),
    )
    ws.conditional_formatting.add(
        rng,
        FormulaRule(
            formula=[f"AND(ISNUMBER({first}),{first}<0)"],
            font=Font(name=FONT, color=C["red"], bold=True),
        ),
    )


def col(i):  # 1 -> A
    s = ""
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


# FONT = "Arial"
# C = dict(  # noqa: C408
#     navy="1F3864",
#     blue="2E75B6",
#     teal="2A9D8F",
#     gold="E9C46A",
#     grey="7F8C9A",
#     light="F2F5F9",
#     mid="D9E1EC",
#     white="FFFFFF",
#     text="1F2937",
#     green="1E7B34",
#     red="C0392B",
#     amber="FFF3CD",
#     input_blue="0000FF",
# )
# CAT_COLORS = [C["navy"], C["blue"], C["teal"], C["gold"], C["grey"]]

# # KPIs / category summary you supplied -> used ONLY for the reconciliation table
# SUPPLIED_KPI = dict(  # noqa: C408
#     total_value_usd=60291.681599999996,
#     total_pl_usd=-2784.7184000000016,
#     total_pl_pct=-5.1,
#     best_performer="bitcoin",
#     worst_performer="chainlink",
#     holdings_valued=10,
#     holdings_total=11,
# )
# SUPPLIED_CAT = {
#     "Layer 1": (48551.4, -2891.3991),
#     "Payments": (9056.18, 1776.176),
#     "Oracle": (2688.0, -1662.0),
#     "Meme": (0.0, 0.0),
# }

# thin = Side(style="thin", color=C["mid"])
# BOX = Border(left=thin, right=thin, top=thin, bottom=thin)
# BOTTOM = Border(bottom=Side(style="medium", color=C["navy"]))

# FMT_USD0 = '$#,##0;($#,##0);"-"'
# FMT_USD2 = '$#,##0.00;($#,##0.00);"-"'
# FMT_PRICE = "$#,##0.00####"
# FMT_PCT = '0.0%;(0.0%);"-"'
# FMT_QTY = "#,##0.########"


# def f(size=10, bold=False, color=C["text"], italic=False):
#     return Font(name=FONT, size=size, bold=bold, color=color, italic=italic)


# def fill(hex_):
#     return PatternFill("solid", start_color=hex_, end_color=hex_)


# def put(ws, ref, value=None, font=None, bg=None, fmt=None, align=None, border=None):
#     c = ws[ref]
#     if value is not None:
#         c.value = value
#     c.font = font or f()
#     if bg:
#         c.fill = fill(bg)
#     if fmt:
#         c.number_format = fmt
#     if align:
#         c.alignment = align
#     if border:
#         c.border = border
#     return c


# def paint(ws, rng, bg=None, border=None):
#     for row in ws[rng]:
#         for c in row:
#             if bg:
#                 c.fill = fill(bg)
#             if border:
#                 c.border = border


# def banner(ws, rng, text, sub_ref=None, sub=None):
#     first = rng.split(":")[0]
#     ws.merge_cells(rng)
#     paint(ws, rng, bg=C["navy"])
#     put(
#         ws,
#         first,
#         text,
#         f(18, True, C["white"]),
#         C["navy"],
#         align=Alignment(horizontal="left", vertical="center", indent=1),
#     )
#     if sub_ref:
#         put(ws, sub_ref, sub, f(9, False, C["grey"], italic=True))


# def section(ws, rng, text):
#     first = rng.split(":")[0]
#     ws.merge_cells(rng)
#     paint(ws, rng, bg=C["light"])
#     put(
#         ws,
#         first,
#         text,
#         f(11, True, C["navy"]),
#         C["light"],
#         align=Alignment(vertical="center", indent=1),
#     )
#     for row in ws[rng]:
#         for c in row:
#             c.border = BOTTOM


# def th(ws, ref, text, align="center"):
#     put(
#         ws,
#         ref,
#         text,
#         f(10, True, C["white"]),
#         C["navy"],
#         align=Alignment(horizontal=align, vertical="center", wrap_text=True),
#         border=BOX,
#     )


# def widths(ws, mapping):
#     for col, w in mapping.items():
#         ws.column_dimensions[col].width = w


# def pl_colors(ws, rng, first_cell):
#     """green / red font for positive / negative numbers (guards text and blanks)"""
#     ws.conditional_formatting.add(
#         rng,
#         FormulaRule(
#             formula=[f"AND(ISNUMBER({first_cell}),{first_cell}>0)"],
#             font=Font(name=FONT, color=C["green"], bold=True),
#         ),
#     )
#     ws.conditional_formatting.add(
#         rng,
#         FormulaRule(
#             formula=[f"AND(ISNUMBER({first_cell}),{first_cell}<0)"],
#             font=Font(name=FONT, color=C["red"], bold=True),
#         ),
#     )
