
from datetime import datetime, timezone
import feedparser
import pandas as pd
import requests
import streamlit as st

API = "https://www.deribit.com/api/v2/public/"


@st.cache_data(ttl=60)
def get(method, **params):
    r = requests.get(API + method, params=params, timeout=15)
    r.raise_for_status()
    return r.json()["result"]


def load_chain():
    rows = []
    for x in get("get_book_summary_by_currency", currency="BTC", kind="option"):
        _, expiry, strike, side = x["instrument_name"].split("-")
        day = datetime.strptime(expiry, "%d%b%y").replace(hour=8, tzinfo=timezone.utc)
        if day > datetime.now(timezone.utc):
            rows.append({"expiry": day.date(), "strike": int(strike), "side": side,
                         "OI": x["open_interest"], "IV": x["mark_iv"],
                         "volume": x["volume"]})
    return pd.DataFrame(rows)


def max_pain(df):
    def payout(price):
        value = (price - df.strike).where(df.side == "C", df.strike - price)
        return (value.clip(lower=0) * df.OI).sum()
    return min(df.strike.unique(), key=payout)


st.set_page_config(page_title="Meher AI", layout="wide")
st.title("Meher AI")
st.button("Refresh")

try:
    price = get("get_index_price", index_name="btc_usd")["index_price"]
    chain = load_chain()
    expiry = st.selectbox("Expiry", sorted(chain.expiry.unique()))
    df = chain[chain.expiry == expiry]
    oi = df.groupby("side").OI.sum()
    calls, puts = oi.get("C", 0), oi.get("P", 0)

    a, b, c = st.columns(3)
    a.metric("BTC price", f"${price:,.0f}")
    b.metric("PCR (OI)", f"{puts / calls:.2f}" if calls else "-")
    c.metric("Max pain", f"${max_pain(df):,.0f}")

    table = df.pivot_table(index="strike", columns="side", values=["OI", "IV", "volume"])
    table.columns = [f"{'Call' if s == 'C' else 'Put'} {m}" for m, s in table.columns]
    st.subheader("Open interest")
    st.bar_chart(table.filter(like="OI"), stack=False)
    st.subheader("Option chain")
    st.dataframe(table, use_container_width=True)
except Exception as e:
    st.error(f"Data nahi mila: {e}")

st.subheader("News")
for url in ["https://www.coindesk.com/arc/outboundfeeds/rss/",
            "https://cointelegraph.com/rss"]:
    for item in feedparser.parse(url).entries[:5]:
        st.markdown(f"- [{item.title}]({item.link})")
