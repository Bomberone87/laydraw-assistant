import streamlit as st
import pandas as pd
from datetime import datetime
import os

# Lista metodi chiusura
CHIUSURA_OPTIONS = [
    "Cash-out",
    "Back manuale completo (green perfetto)",
    "Back manuale ridotto (lock parziale)",
    "Chiuso in rosso (stop loss)",
    "Chiuso break even",
    "Altro / manuale"
]

# Configurazione
INITIAL_BANKROLL = 900.0
COMMISSION = 0.045
FILE_NAME = "laydraw_tracker.xlsx"

# Carica dati da Excel
@st.cache_data(ttl=5)
def load_data():
    if os.path.exists(FILE_NAME):
        try:
            df = pd.read_excel(FILE_NAME)
            df['Profit Reale'] = pd.to_numeric(df['Profit Reale'].astype(str).str.replace(',', '.'), errors='coerce')
            df = df.dropna(subset=['Profit Reale'])
            profit_sum = df['Profit Reale'].sum()
            bankroll = INITIAL_BANKROLL + profit_sum
            total = len(df)
            wins = len(df[df['Profit Reale'] > 0])
            win_rate = (wins / total * 100) if total > 0 else 0
            roi = ((bankroll - INITIAL_BANKROLL) / INITIAL_BANKROLL * 100) if INITIAL_BANKROLL > 0 else 0
            max_dd = 0.0  # semplificato
            return df, bankroll, total, win_rate, roi, max_dd
        except Exception as e:
            st.error(f"Errore lettura Excel: {e}")
    return pd.DataFrame(columns=["Data", "Partita", "Lay Odds", "Exit Odds", "Stake", "Profit Reale", "Bankroll", "Metodo Chiusura"]), INITIAL_BANKROLL, 0, 0.0, 0.0, 0.0

df, bankroll, total_trades, win_rate, roi, max_dd = load_data()

def dynamic_target(minute):
    if 10 <= minute <= 14: return 2.30
    elif 15 <= minute <= 20: return 2.20
    elif 21 <= minute <= 25: return 2.10
    else: return 2.05

st.set_page_config(page_title="LayDraw Assistant", layout="wide", page_icon="⚽")

st.title("LayDraw Assistant PRO")

tab1, tab2 = st.tabs(["Nuovo Trade", "Statistiche & Storico"])

with tab1:
    st.subheader("Inserisci i dati del trade")

    col1, col2 = st.columns([3, 2])

    with col1:
        partita = st.text_input("Descrizione Partita", placeholder="es. Inter - Milan")
        lay_odds = st.number_input("Quota LAY ingresso", min_value=1.5, max_value=5.5, value=2.90, step=0.01, format="%.2f")
        minuto = st.number_input("Minuto partita", min_value=5, max_value=74, value=15, step=1)
        rischio_perc = st.number_input("Rischio % per trade", min_value=0.5, max_value=3.0, value=2.0, step=0.1)

    if st.button("Calcola Stake", type="primary"):
        if lay_odds <= 1.01 or minuto < 5 or minuto > 74:
            st.error("Valori non validi")
        else:
            liability = bankroll * (rischio_perc / 100)
            stake = liability / (lay_odds - 1)
            target = dynamic_target(minuto)
            sl = lay_odds + 0.30 if minuto < 60 else lay_odds + 0.20
            suggested_exit = max(lay_odds - 0.25, target)

            status = "INGRESSO IDEALE" if 12 <= minuto <= 28 and 2.60 <= lay_odds <= 3.30 else \
                     "INGRESSO MODERATO" if 10 <= minuto <= 35 else "INGRESSO RISCHIOSO"
            color = "#00ff9f" if status == "INGRESSO IDEALE" else "#ffaa00" if status == "INGRESSO MODERATO" else "#ff4d4d"

            st.markdown(f"<h3 style='color:{color};'>{status}</h3>", unsafe_allow_html=True)
            st.markdown(f"<b>Target green:</b> {target:.2f} | <b>Uscita suggerita:</b> {suggested_exit:.2f} | <b>SL:</b> {sl:.2f}", unsafe_allow_html=True)
            st.write(f"**Stake:** {stake:.2f} € | **Liability:** {liability:.2f} € | **Bankroll:** {bankroll:.2f} €")

            st.session_state.lay_odds = lay_odds
            st.session_state.stake = stake
            st.session_state.ready = True

    if 'ready' in st.session_state and st.session_state.ready:
        st.subheader("Chiudi Trade")
        exit_odds = st.number_input("Quota uscita (back draw)", min_value=1.01, value=2.5, step=0.01, format="%.2f")

        if st.button("Simula Chiusura"):
            lay = st.session_state.lay_odds
            stake = st.session_state.stake
            diff = exit_odds - lay

            if diff > 0.4:
                profit_approx = stake * (diff / exit_odds) * 0.8
                profit_net = profit_approx * (1 - COMMISSION) if profit_approx > 0 else profit_approx
                profit_net = round(profit_net, 2)
                st.success(f"**Quota SALITA (gol?)** → Profit stimato: **+{profit_net:.2f} €**\nSuggerito: cash-out o back ridotto ~{stake * 0.5:.2f} € @ {exit_odds:.2f}")
            elif diff < -0.1:
                profit_gross = stake * (lay - exit_odds) / exit_odds
                profit_net = profit_gross * (1 - COMMISSION) if profit_gross > 0 else profit_gross
                profit_net = round(profit_net, 2)
                approx_back = (stake * lay) / exit_odds
                st.info(f"**Profit stimato:** {profit_net:+.2f} €\n**Back suggerito:** {approx_back:.2f} € @ {exit_odds:.2f}")
            else:
                st.warning("Quota stabile ≈ break even")

            st.session_state.profit_sim = profit_net
            st.session_state.exit_odds = exit_odds

        if 'profit_sim' in st.session_state:
            st.subheader("Inserisci profitto reale (da Betfair)")
            profit_reale = st.number_input("Profitto NETTO reale dopo commissione", value=st.session_state.profit_sim, step=0.01, format="%.2f")

            metodo = st.selectbox("Metodo chiusura reale", CHIUSURA_OPTIONS)

            if st.button("Salva Trade"):
                try:
                    if not os.path.exists(FILE_NAME):
                        df_new = pd.DataFrame(columns=["Data", "Partita", "Lay Odds", "Exit Odds", "Stake", "Profit Reale", "Bankroll", "Metodo Chiusura"])
                    else:
                        df_new = pd.read_excel(FILE_NAME)

                    new_row = {
                        "Data": datetime.now().strftime("%d/%m/%Y %H:%M"),
                        "Partita": partita,
                        "Lay Odds": round(st.session_state.lay_odds, 2),
                        "Exit Odds": st.session_state.exit_odds,
                        "Stake": round(st.session_state.stake, 2),
                        "Profit Reale": profit_reale,
                        "Bankroll": round(bankroll + profit_reale, 2),
                        "Metodo Chiusura": metodo
                    }

                    df_new = pd.concat([df_new, pd.DataFrame([new_row])], ignore_index=True)
                    df_new.to_excel(FILE_NAME, index=False)

                    st.success(f"Trade salvato! Profit reale: **{profit_reale:+.2f} €** | Nuovo bankroll: **{bankroll + profit_reale:.2f} €**")
                    st.session_state.clear()
                except Exception as e:
                    st.error(f"Errore salvataggio: {str(e)}")

with tab2:
    st.subheader("Statistiche & Storico")
    col1, col2, col3 = st.columns(3)
    col1.metric("Bankroll", f"{bankroll:.2f} €")
    col2.metric("Profit Tot", f"{sum(df['Profit Reale'] if not df.empty else []):+.2f} €")
    col3.metric("Max DD", f"{max_dd:.2f} €")

    col4, col5, col6 = st.columns(3)
    col4.metric("Trade", total_trades)
    col5.metric("Win Rate", f"{win_rate:.1f}%")
    col6.metric("ROI", f"{roi:.1f}%")

    if st.button("Aggiorna da Excel"):
        st.cache_data.clear()
        st.rerun()

    st.subheader("Storico Trade")
    st.dataframe(df.sort_values("Data", ascending=False))

    # Cancellazione riga specifica
    if not df.empty:
        st.subheader("Cancella riga specifica")
        df_display = df.copy()
        df_display['Descrizione Riga'] = df_display.apply(
            lambda row: f"{row['Data']} - {row['Partita']} - Profit: {row['Profit Reale']:+.2f} € (Metodo: {row['Metodo Chiusura']})",
            axis=1
        )

        riga_selezionata = st.selectbox("Seleziona la riga da cancellare", df_display['Descrizione Riga'].tolist(), key="select_cancella")

        if riga_selezionata:
            st.warning(f"Stai per cancellare: **{riga_selezionata}**")
            if st.button("Conferma cancellazione"):
                indice = df_display[df_display['Descrizione Riga'] == riga_selezionata].index[0]
                df = df.drop(indice)
                df.to_excel(FILE_NAME, index=False)
                st.success("Riga cancellata correttamente!")
                st.cache_data.clear()
                st.rerun()
    else:
        st.info("Nessuna riga da cancellare (storico vuoto)")