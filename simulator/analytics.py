"""Turns simulation results into a yearly table, extra stats and CSV text."""

import pandas as pd


def yearly_dataframe(result):
    """Return a table with one row per year, plus a gain column."""
    df = pd.DataFrame(result["yearly"])
    df["gain"] = df["nominal_median"] - df["invested"]
    return df


def summary_stats(result):
    """Return stats of the final corpus that the engine does not calculate."""
    # Each row is a path and each column a month, so [:, -1] is the last month.
    final_corpus = pd.Series(result["paths"][:, -1])
    # float() gives plain Python numbers, which are safe to send as JSON.
    return {
        "mean": float(final_corpus.mean()),
        "std_dev": float(final_corpus.std()),
        "worst": float(final_corpus.min()),
        "best": float(final_corpus.max()),
    }


def _safe_csv_cell(value):
    """Prefix text cells that start with spreadsheet formula characters."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def to_csv(df):
    """Return the table as CSV text, rounded to 2 decimals and formula-safe."""
    safe_df = df.round(2).copy()
    for col in safe_df.select_dtypes(include=["object", "string"]).columns:
        safe_df[col] = safe_df[col].map(_safe_csv_cell)
    return safe_df.to_csv(index=False)
