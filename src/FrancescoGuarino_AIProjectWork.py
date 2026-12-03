import os
import re
from openai import OpenAI
from FrancescoGuarino_DBProjectWork import get_conn

try:
    import settings as _settings
except ImportError:
    _settings = None

SCHEMA_DB4 = """
Tabelle PostgreSQL disponibili:
- dipartimento(id, nome, citta, budget)
- dipendente(id, nome, cognome, stipendio, data_assunzione, dipartimento_id)
"""


# Recupera la API key da parametro, variabile d'ambiente o file locale settings.py
def _ottieni_api_key(api_key=None):
    chiave = (
        api_key
        or os.getenv("OPENAI_API_KEY")
        or (getattr(_settings, "OPENAI_API_KEY", None) if _settings else None)
    )
    if not chiave or chiave.startswith("INSERISCI_"):
        raise ValueError("API key mancante: imposta OPENAI_API_KEY o settings.py.")
    return chiave.strip()


# Invia la domanda in italiano e lo schema DB a OpenAI e restituisce solo la query SQL pulita
def genera_query_sql(domanda_utente, api_key=None, model="gpt-5"):
    client = OpenAI(api_key=_ottieni_api_key(api_key))

    istruzioni = (
        "Genera SOLO una query SQL di lettura (SELECT) per PostgreSQL basata sullo schema. "
        "Niente spiegazioni, commenti o markdown."
    )
    prompt = f"{SCHEMA_DB4}\nDomanda: {domanda_utente}"

    risposta = client.responses.create(
        model=model,
        instructions=istruzioni,
        input=prompt,
    )

    sql = (risposta.output_text or "").strip()
    return re.sub(r"^```(?:sql)?\s*|\s*```$", "", sql, flags=re.IGNORECASE).strip()


# Controlla che la query sia di sola lettura (SELECT/WITH) e non contenga comandi di modifica o cancellazione
def _è_select_sicura(query_sql):
    if not query_sql:
        return False
    inizio = query_sql.lstrip().upper()
    if not (inizio.startswith("SELECT") or inizio.startswith("WITH")):
        return False
    vietate = r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|GRANT|REVOKE)\b"
    return re.search(vietate, inizio) is None


# Esegue la query SELECT su PostgreSQL tramite psycopg2 e restituisce nomi colonne e righe
def esegui_query_lettura(query_sql):
    if not _è_select_sicura(query_sql):
        raise ValueError("Sono consentite solo query di lettura SELECT.")

    conn = get_conn()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(query_sql)
                righe = cur.fetchall()
                colonne = [desc[0] for desc in cur.description] if cur.description else []
        return colonne, righe
    finally:
        conn.close()


# Coordina l'intero flusso: chiede la domanda, genera la SQL, la mostra, la esegue e stampa il risultato
def assistente_sql_nl(api_key=None):
    domanda = input("Domanda sui dati in italiano: ").strip()
    if not domanda:
        print("Nessuna domanda inserita.")
        return

    try:
        query_sql = genera_query_sql(domanda, api_key=api_key)
        print("\nQuery SQL generata:")
        print(query_sql)

        colonne, righe = esegui_query_lettura(query_sql)
        print("\nRisultato:")
        if not righe:
            print("Nessun risultato.")
            return
        if colonne:
            print(" | ".join(colonne))
            print("-" * 35)
        for riga in righe:
            print(riga)
    except Exception as e:
        print(f"\nErrore: {e}")