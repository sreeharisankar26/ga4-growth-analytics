"""Map GA4 source/medium to a small channel grouping.

The obfuscated GA4 sample replaces many values with '<Other>' or '(data deleted)'.
Those go to 'Unknown' and are reported, never silently dropped.
"""
import pandas as pd

UNKNOWN_VALUES = {"<other>", "(data deleted)", "(not set)", ""}


def channel(source, medium) -> str:
    s = None if pd.isna(source) else str(source).strip()
    m = None if pd.isna(medium) else str(medium).strip().lower()
    if m is None or m in UNKNOWN_VALUES:
        return "Unknown"
    if m == "(none)" or s == "(direct)":
        return "Direct"
    if m == "organic":
        return "Organic Search"
    if m in {"cpc", "ppc", "paid", "paidsearch"}:
        return "Paid Search"
    if m in {"cpm", "display", "banner"}:
        return "Display"
    if m == "referral":
        # the store's own domains: navigation between subdomains or a return from checkout
        if s and "googlemerchandisestore.com" in s:
            return "Self-referral"
        return "Referral"
    if m == "email":
        return "Email"
    if m in {"social", "social-network", "sm"}:
        return "Social"
    if m == "affiliate":
        return "Affiliate"
    return "Other"


def add_channels(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["channel"] = [channel(s, m) for s, m in zip(df["session_source"], df["session_medium"])]
    df["user_first_channel"] = [
        channel(s, m) for s, m in zip(df["user_first_source"], df["user_first_medium"])
    ]
    return df
