import streamlit as st
import pandas as pd
from datetime import datetime
import io
from github import Github
from github.GithubException import UnknownObjectException

# --- CONFIGURAZIONE ---
st.set_page_config(page_title="Gestione Flotta", layout="wide")  # deve essere il primo comando st

FILE_PRINCIPALE = "flotta.xlsx"
FILE_STORICO = "storico_assegnazioni.xlsx"
BRANCH = "dati"  # branch separato, così il salvataggio non riavvia l'app


# --- LETTURA / SCRITTURA SU GITHUB ---
def _repo():
    return Github(st.secrets["GITHUB_TOKEN"]).get_repo(st.secrets["GITHUB_REPO"])


def leggi_excel(nome_file):
    """Legge un Excel da GitHub. Restituisce None se il file non esiste."""
    try:
        f = _repo().get_contents(nome_file, ref=BRANCH)
        return pd.read_excel(io.BytesIO(f.decoded_content))
    except UnknownObjectException:
        return None


def scrivi_excel(nome_file, df):
    """Salva il DataFrame come Excel su GitHub (lo crea se non esiste)."""
    repo = _repo()
    buf = io.BytesIO()
    df.to_excel(buf, index=False)
    contenuto = buf.getvalue()
    msg = f"Aggiornamento {nome_file} - {datetime.now():%Y-%m-%d %H:%M}"
    try:
        f = repo.get_contents(nome_file, ref=BRANCH)
        repo.update_file(nome_file, msg, contenuto, f.sha, branch=BRANCH)
    except UnknownObjectException:
        repo.create_file(nome_file, msg, contenuto, branch=BRANCH)


# --- LOGICA RIASSEGNAZIONE ---
def registra_riassegnazione(targa_input, nuovo_operatore):
    try:
        df_p = leggi_excel(FILE_PRINCIPALE)
        if df_p is None:
            return False, f"❌ Errore: Il file '{FILE_PRINCIPALE}' non esiste."

        df_p.columns = [c.strip().lower() for c in df_p.columns]

        col_targa = 'targa'
        col_operatore = 'operatore'
        col_data = 'data_assegnazione'

        df_p[col_targa] = df_p[col_targa].astype(str).str.strip().str.upper()
        targa_input = targa_input.strip().upper()

        if targa_input in df_p[col_targa].values:
            idx = df_p.index[df_p[col_targa] == targa_input][0]

            vecchio_op = df_p.at[idx, col_operatore]
            data_fine = datetime.now().strftime("%Y-%m-%d")

            # --- AGGIORNAMENTO STORICO ---
            df_new_st = pd.DataFrame({
                "Targa": [targa_input],
                "Operatore_Precedente": [vecchio_op],
                "Nuovo_Operatore": [nuovo_operatore],
                "Data_Cambio": [data_fine],
            })

            df_st_esistente = leggi_excel(FILE_STORICO)
            if df_st_esistente is not None:
                df_finale_st = pd.concat([df_st_esistente, df_new_st], ignore_index=True)
            else:
                df_finale_st = df_new_st

            scrivi_excel(FILE_STORICO, df_finale_st)

            # --- AGGIORNAMENTO PRINCIPALE ---
            df_p.at[idx, col_operatore] = nuovo_operatore
            df_p.at[idx, col_data] = data_fine
            scrivi_excel(FILE_PRINCIPALE, df_p)

            return True, f"✅ Riassegnazione completata per **{targa_input}**."
        else:
            return False, f"❌ Targa **{targa_input}** non trovata."

    except Exception as e:
        return False, f"⚠️ Errore: {e}"


# --- EXCEL MULTI-TAB PER IL DOWNLOAD ---
def crea_excel_completo(df_p, df_s):
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        if df_p is not None:
            df_p.to_excel(writer, sheet_name='Stato Attuale', index=False)
        if df_s is not None:
            df_s.to_excel(writer, sheet_name='Storico Passaggi', index=False)
    return output.getvalue()


# --- INTERFACCIA STREAMLIT ---
st.image("domys_logo.png", width=150)
st.title("🚗 Gestione Flotta Aziendale")

col1, col2 = st.columns(2)
with col1:
    targa = st.text_input("Inserisci Targa", placeholder="es. GX834SK").strip().upper()
with col2:
    nuovo = st.text_input("Nuovo Operatore", placeholder="es. FINE RENT").strip().upper()

if st.button("Conferma Riassegnazione", use_container_width=True):
    if targa and nuovo:
        with st.spinner("Salvataggio in corso..."):
            successo, messaggio = registra_riassegnazione(targa, nuovo)
        if successo:
            st.success(messaggio)
            st.balloons()
        else:
            st.error(messaggio)
    else:
        st.warning("⚠️ Compila entrambi i campi.")

st.divider()

# Letti dopo il pulsante, così mostrano già i dati aggiornati
df_attuale = leggi_excel(FILE_PRINCIPALE)
df_st = leggi_excel(FILE_STORICO)

# --- SEZIONE DOWNLOAD E STATO ATTUALE ---
col_titolo, col_download = st.columns([3, 1])

with col_titolo:
    st.subheader("📊 Stato Attuale Flotta")

if df_attuale is not None:
    with col_download:
        st.download_button(
            label="📥 Scarica Report Completo (2 Tab)",
            data=crea_excel_completo(df_attuale, df_st),
            file_name=f"report_flotta_{datetime.now().strftime('%Y%m%d')}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    st.dataframe(df_attuale, use_container_width=True)
else:
    st.error(f"File '{FILE_PRINCIPALE}' non trovato sul branch '{BRANCH}'.")

# --- SEZIONE STORICO MOVIMENTI ---
st.divider()
st.subheader("📜 Storico Movimenti (Log)")

if df_st is not None:
    st.dataframe(df_st.sort_index(ascending=False), use_container_width=True)
else:
    st.info("Nessun movimento registrato nello storico.")
