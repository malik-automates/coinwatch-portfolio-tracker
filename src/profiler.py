import logging

import pandas as pd


def inspect_watchlist_data(
    df: pd.DataFrame, log: logging.Logger, label: str = "DataFrame"
) -> list[str] | None:
    if df is None:
        log.error("Watchlist DataFrame not found!")
        return None

    divider = "=" * 72
    missing_count = df.isnull().sum()
    missing_pct = (missing_count / max(len(df), 1) * 100).round(1)
    missing_df = pd.DataFrame({"Count": missing_count, "% Missing": missing_pct})
    actual_missing = missing_df[missing_df["Count"] > 0]
    missing_cells = int(missing_count.sum())
    duplicate_count = int(df.duplicated().sum())
    health = (
        "✨ LOOKING GOOD"
        if not df.empty and not missing_cells and not duplicate_count
        else "🔎 NEEDS A CLOSER LOOK"
    )

    report = [
        f"✨ WATCHLIST DATA SPOTLIGHT: {label.upper()} ✨\n",
        f"{divider}\n",
        f"  {health}\n",
        (
            f"  {len(df):,} rows  |  {len(df.columns)} columns  |  "
            f"{missing_cells:,} missing values  |  {duplicate_count:,} duplicates\n"
        ),
        f"{divider}\n",
        "\n🧱 COLUMNS\n",
    ]

    if len(df.columns):
        report.extend(f"  • {column}\n" for column in df.columns)
    else:
        report.append("  No columns found.\n")

    report.extend(
        [
            "\n🧪 DATA TYPES\n",
            f"{df.dtypes.to_string()}\n",
            "\n🕳️ MISSING VALUES\n",
        ]
    )
    if actual_missing.empty:
        report.append("  None — every column is complete.\n")
    else:
        report.append(f"{actual_missing.to_string()}\n")

    numeric_cols = df.select_dtypes(include="number")
    if not numeric_cols.empty:
        report.extend(
            [
                "\n📈 NUMERIC SNAPSHOT\n",
                f"{numeric_cols.describe().to_string()}\n",
            ]
        )

    report.extend(
        [
            "\n♻️ DUPLICATE CHECK\n",
            f"  {duplicate_count:,} duplicate rows\n",
            "\n👀 FIRST 5 ROWS\n",
            f"{df.head(5).to_string()}\n",
            f"\n{divider}\n",
        ]
    )
    return report
