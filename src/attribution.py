"""Channel attribution on user-level session paths.

Self-referral sessions inherit the previous touch (Direct if first).
Path for a converter = channels of their sessions up to and including the first purchase session.
Path for a non-converter = channels of all their sessions in the window.
Conversion = first purchase per user; value = revenue of that purchase session.

Models: first-touch, last-touch, linear (heuristic, applied to conversions and revenue),
and a first-order Markov chain with removal effects (conversions), with bootstrap CIs.
"""
import numpy as np
import pandas as pd


def _attribution_channel(d: pd.DataFrame) -> pd.Series:
    """Self-referral sessions carry no new source: credit the user's previous touch,
    or Direct when it is their first session (GA's treatment of excluded referrals)."""
    ch = d["channel"].where(d["channel"] != "Self-referral")
    ch = ch.groupby(d["user_pseudo_id"]).ffill()
    return ch.fillna("Direct")


def build_paths(df: pd.DataFrame) -> pd.DataFrame:
    d = df.sort_values(["user_pseudo_id", "session_start_ts"])[
        ["user_pseudo_id", "channel", "did_purchase", "revenue_usd"]
    ].copy()
    d["channel"] = _attribution_channel(d)
    # sessions up to and including the first purchase
    d["purch_before"] = d.groupby("user_pseudo_id")["did_purchase"].cumsum() - d["did_purchase"]
    d = d[d["purch_before"] == 0]
    g = d.groupby("user_pseudo_id", sort=False)
    paths = pd.DataFrame({
        "path": g["channel"].agg(tuple),
        "converted": g["did_purchase"].max().astype(int),
        "value": g.apply(lambda x: x.loc[x["did_purchase"] == 1, "revenue_usd"].sum(), include_groups=False),
    }).reset_index()
    paths["length"] = paths["path"].map(len)
    return paths


def heuristic(paths: pd.DataFrame) -> pd.DataFrame:
    conv = paths[paths["converted"] == 1]
    rec = []
    for p, v in zip(conv["path"], conv["value"]):
        n = len(p)
        rec.append(("first_touch", p[0], 1.0, v))
        rec.append(("last_touch", p[-1], 1.0, v))
        for c in p:
            rec.append(("linear", c, 1.0 / n, v / n))
    r = pd.DataFrame(rec, columns=["model", "channel", "conversions", "revenue"])
    return r.groupby(["model", "channel"], as_index=False)[["conversions", "revenue"]].sum()


class _Chain:
    """Pre-indexes unique (path, converted) groups so bootstrap resamples are cheap."""

    def __init__(self, paths: pd.DataFrame):
        uniq = paths.groupby(["path", "converted"]).size().reset_index(name="n")
        self.channels = sorted({c for p in uniq["path"] for c in p})
        C = len(self.channels)
        idx = {c: i for i, c in enumerate(self.channels)}
        # state ids: 0..C-1 channels, C start, C+1 conv, C+2 null
        self.S, self.CONV, self.NULL = C, C + 1, C + 2
        self.n_states = C + 3
        T = np.zeros((len(uniq), self.n_states * self.n_states))
        for r, (p, conv) in enumerate(zip(uniq["path"], uniq["converted"])):
            seq = [self.S] + [idx[c] for c in p] + [self.CONV if conv else self.NULL]
            for a, b in zip(seq[:-1], seq[1:]):
                T[r, a * self.n_states + b] += 1
        self.T = T
        self.counts = uniq["n"].to_numpy()
        self.converted = uniq["converted"].to_numpy()

    def _p_conv(self, M: np.ndarray, removed: int | None = None) -> float:
        C = len(self.channels)
        M = M.copy()
        if removed is not None:
            M[:, self.NULL] += M[:, removed]
            M[:, removed] = 0
            M[removed, :] = 0
        trans = list(range(C)) + [self.S]
        rows = M[trans]
        tot = rows.sum(axis=1, keepdims=True)
        P = np.divide(rows, tot, out=np.zeros_like(rows), where=tot > 0)
        Q = P[:, trans]
        R = P[:, [self.CONV]]
        B = np.linalg.solve(np.eye(len(trans)) - Q, R)
        return float(B[-1, 0])

    def removal_effects(self, weights: np.ndarray) -> np.ndarray:
        M = (weights @ self.T).reshape(self.n_states, self.n_states)
        base = self._p_conv(M)
        if base == 0:
            return np.full(len(self.channels), np.nan)
        return np.array([1 - self._p_conv(M, i) / base for i in range(len(self.channels))])


def markov(paths: pd.DataFrame, n_boot: int = 200, seed: int = 42) -> pd.DataFrame:
    ch = _Chain(paths)
    total_conv = int(paths["converted"].sum())
    re = ch.removal_effects(ch.counts.astype(float))
    share = re / re.sum()
    rng = np.random.default_rng(seed)
    N = ch.counts.sum()
    boots = []
    for _ in range(n_boot):
        w = rng.multinomial(N, ch.counts / N).astype(float)
        r = ch.removal_effects(w)
        boots.append(r / np.nansum(r))
    boots = np.array(boots)
    return pd.DataFrame({
        "channel": ch.channels,
        "removal_effect": re,
        "share": share,
        "share_ci_low": np.nanpercentile(boots, 2.5, axis=0),
        "share_ci_high": np.nanpercentile(boots, 97.5, axis=0),
        "conversions": share * total_conv,
    }).sort_values("share", ascending=False)


def compare(paths: pd.DataFrame, n_boot: int = 200) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Returns (wide conversion-credit table by model, markov detail)."""
    h = heuristic(paths)
    m = markov(paths, n_boot=n_boot)
    wide = h.pivot(index="channel", columns="model", values="conversions")
    wide["markov"] = m.set_index("channel")["conversions"]
    wide = wide.fillna(0)
    shares = wide / wide.sum()
    shares.columns = [f"{c}_share" for c in shares.columns]
    out = pd.concat([wide, shares], axis=1).reset_index()
    out["markov_vs_last_pp"] = 100 * (out["markov_share"] - out["last_touch_share"])
    return out.sort_values("last_touch", ascending=False), m


def path_stats(paths: pd.DataFrame) -> dict:
    conv = paths[paths["converted"] == 1]
    return {
        "users": int(len(paths)),
        "converters": int(len(conv)),
        "converter_share_multi_session": float((conv["length"] > 1).mean()) if len(conv) else float("nan"),
        "converter_share_multi_channel": float(conv["path"].map(lambda p: len(set(p)) > 1).mean()) if len(conv) else float("nan"),
        "median_sessions_to_convert": float(conv["length"].median()) if len(conv) else float("nan"),
    }
