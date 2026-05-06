Import streamlit as st
import pandas as pd
import pandas_ta as ta
import requests
st.set_page_config(page_title="Crypto Sentinel Pro", layout="wide")
st.title("🚀 Crypto Sentinel - Analisi Quantitativa Avanzata")
W = {'fng': 0.20, 'mom': 0.15, 'rsi': 0.20, 'vol_mcap': 0.15, 'ath': 0.15, 'dom': 0.15}
@st.cache_data(ttl=900)
def get_fng() -> float:
    """Fear & Greed Index normalizzato [0, 1]. Cachato separatamente."""
    try:
        val = requests.get("https://api.alternative.me/fng/", timeout=10).json()
        return int(val['data'][0]['value']) / 100
    except Exception:
        return 0.5  # fallback neutro
@st.cache_data(ttl=900)
def get_market_data():
    # 1. BTC Dominance
    try:
        global_data = requests.get(
            "https://api.coingecko.com/api/v3/global", timeout=10
        ).json()['data']
        btc_dom = global_data['market_cap_percentage']['btc'] / 100
    except Exception:
        btc_dom = 0.50  # fallback neutro
    # 2. Fear & Greed (una sola chiamata, fuori dal loop)
    fng_val = get_fng()
    # 3. Dati coin
    coins = "bitcoin,ethereum,compound,solana"
    try:
        cg = requests.get(
            f"https://api.coingecko.com/api/v3/coins/markets"
            f"?vs_currency=usd&ids={coins}",
            timeout=10
        ).json()
    except Exception:
        st.error("Errore nel recupero dati CoinGecko.")
        return pd.DataFrame()
    data_list = []
    for coin in cg:
        try:
            # RSI su storico 30gg (più margine per length=14)
            hist = requests.get(
                f"https://api.coingecko.com/api/v3/coins/{coin['id']}"
                f"/market_chart?vs_currency=usd&days=30",
                timeout=10
            ).json()
            df_hist = pd.DataFrame(hist['prices'], columns=['time', 'price'])
            rsi_series = ta.rsi(df_hist['price'], length=14).dropna()
            if rsi_series.empty:
                continue  # salta il coin se RSI non calcolabile
            rsi_val = rsi_series.iloc[-1]
            # Score RSI: clampato in [-1, 1]
            rsi_score = max(-1.0, min(1.0, (50 - rsi_val) / 50))
            # Momentum
            mom = (coin.get('price_change_percentage_24h') or 0) / 100
            # Distanza dall'ATH (normalizzata, clampata)
            ath = coin.get('ath') or 0
            current = coin.get('current_price') or 0
            ath_dist = max(-1.0, (current - ath) / ath) if ath else 0
            # Volume / Market Cap
            vol = coin.get('total_volume') or 0
            mcap = coin.get('market_cap') or 1
            vol_mcap = min(1.0, vol / mcap)  # clampato a 1
            # Score composito (pesi W sommano a 1 tra i 5 fattori usati)
            score = (
                fng_val  * W['fng']     +
                mom      * W['mom']     +
                rsi_score* W['rsi']     +
                ath_dist * W['ath']     +
                vol_mcap * W['vol_mcap']
            )
            # Filtro BTC Dominance sulle altcoin
            if coin['symbol'] != 'btc' and btc_dom > 0.50:
                score *= (1 - W['dom'])  # penalità proporzionale al peso dom
            data_list.append({
                'Asset': coin['symbol'].upper(),
                'Score': score * 100,
                'RSI': round(rsi_val, 1),
                'Vol/MCap': round(vol_mcap, 3),
                'ATH Dist': f"{ath_dist:.1%}",
            })
        except Exception as e:
            st.warning(f"Errore su {coin.get('id', '?')}: {e}")
            continue
    return pd.DataFrame(data_list)
df = get_market_data()
if not df.empty:
    for _, row in df.iterrows():
        st.metric(
            row['Asset'],
            f"{row['Score']:.1f}",
            delta="LONG" if row['Score'] > 0 else "SHORT"
        )
    st.dataframe(df.set_index('Asset'))
else:
    st.error("Nessun dato disponibile.")
