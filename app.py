import streamlit as st
import pandas as pd
import plotly.graph_objects as go

# -----------------------
# LOGIN SIMPLES
# -----------------------

def check_login():

    USER = "fisiointer"
    PASSWORD = "1909"

    if "logged" not in st.session_state:
        st.session_state.logged = False

    if not st.session_state.logged:

        st.title("🔒 Login")

        user = st.text_input("Usuário")
        pwd = st.text_input("Senha", type="password")

        if st.button("Entrar"):
            if user == USER and pwd == PASSWORD:
                st.session_state.logged = True
                st.rerun()
            else:
                st.error("Usuário ou senha incorretos")

        st.stop()

check_login()




st.set_page_config(layout="wide")

# -----------------------
# LOAD DATA
# -----------------------
@st.cache_data(ttl=60)
def load_data():

    def load(sheet_id):
        url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:csv"
        return pd.read_csv(url)

    df_avaliacao = load("1zpJVSqzEvqaYpuQas_7ShW6qqx53i70KrCWr_4v9bdQ")
    df_fotos = load("1l5SONJ2sQuY9mwTAAWPtZ6JO3CnGNY-SAQ1CLrpw2Xs")
    df_lesoes = load("1iNLQIejI0KZMqJyCKIvVSboED-sV1chaaRYyAF1mK08")

    df_avaliacao = df_avaliacao.loc[:, ~df_avaliacao.columns.str.contains("Unnamed")]
    df_fotos = df_fotos.loc[:, ~df_fotos.columns.str.contains("Unnamed")]
    df_lesoes = df_lesoes.loc[:, ~df_lesoes.columns.str.contains("Unnamed")]

    return df_avaliacao, df_fotos, df_lesoes

df_avaliacao, df_fotos, df_lesoes = load_data()

# -----------------------
# FUNÇÕES
# -----------------------
def safe(v):
    try:
        if isinstance(v, str):
            v = v.replace(",", ".")
        return float(v)
    except:
        return 0

def format_percent(v):
    v = safe(v)
    if v <= 1:
        v = v * 100
    return f"{v:.1f}%"

def gauge(valor, titulo, min_val=0, max_val=100):

    val = safe(valor)

    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=val,
        number={'font': {'size': 30}},
        title={'text': f"<b>{titulo}</b>", 'font': {'size': 18}},
        gauge={
            'axis': {'range': [min_val, max_val]},
            'bar': {'color': "red"},
            'bgcolor': "white",
            'borderwidth': 2,
            'bordercolor': "black"
        }
    ))

    fig.update_layout(height=220, margin=dict(l=10, r=10, t=50, b=20))
    return fig

def mostrar_imagem(atleta):
    foto = df_fotos[df_fotos["Nome"] == atleta]
    if not foto.empty:
        img = foto["imagem"].values[0]
        if isinstance(img, str) and img.startswith("http"):
            st.image(img, width=120)

# -----------------------
# FILTROS
# -----------------------
st.sidebar.title("Filtros")

atleta = st.sidebar.selectbox(
    "Atleta",
    df_avaliacao["Nome"].dropna().unique()
)

df_atleta = df_avaliacao[df_avaliacao["Nome"] == atleta]

ano = st.sidebar.selectbox(
    "Ano",
    sorted(df_atleta["Ano"].dropna().unique())
)

df_ano = df_atleta[df_atleta["Ano"] == ano]

av = st.sidebar.selectbox(
    "Avaliação",
    sorted(df_ano["Av"].dropna().unique())
)

dados = df_ano[df_ano["Av"] == av]

if dados.empty:
    st.stop()

dados = dados.iloc[0]

# -----------------------
# HEADER
# -----------------------
col1, col2 = st.columns([1, 5])

with col1:
    mostrar_imagem(atleta)

with col2:
    st.title(atleta)
    st.caption(f"Ano: {ano} | Avaliação: {av}")

# -----------------------
# MOBILIDADE
# -----------------------
st.subheader("Mobilidade")

cols = st.columns(4)

variaveis_mob = [
    ("Rot_externa_direita", "Rot Ext D"),
    ("Rot_externa_esquerda", "Rot Ext E"),
    ("Rot_interna_direita", "Rot Int D"),
    ("Rot_interna_esquerda", "Rot Int E"),
]

for col, (var, nome) in zip(cols, variaveis_mob):
    with col:
        st.plotly_chart(gauge(dados.get(var), nome), use_container_width=True)

st.markdown("---")

# -----------------------
# FLEXIBILIDADE
# -----------------------
st.subheader("Flexibilidade")

variaveis_flex = [
    ("Flexão_quadril_direita", "Flex Q D", 0, 160),
    ("Flexão_quadril_esquerda", "Flex Q E", 0, 160),
    ("Dorsiflexão_direita", "Dorsi D", 10, 50),

    ("Dorsiflexão_esquerda", "Dorsi E", 10, 50),
    ("Adutores_direita", "Adutor D", 0, 30),
    ("Adutores_esquerda", "Adutor E", 0, 30),

    ("Reto_femoral_direita", "Reto Fem D", 50, 120),
    ("Reto_femoral_esquerda", "Reto Fem E", 50, 120),
    ("IQT_direita", "IQT D", 90, 180),

    ("IQT_esquerda", "IQT E", 90, 180),
    ("Iliopsoas_direita", "Ilio D", -20, 20),
    ("Iliopsoas_esquerda", "Ilio E", -20, 20),
]

for i in range(0, len(variaveis_flex), 3):
    cols = st.columns(3)

    for col, (var, nome, min_v, max_v) in zip(cols, variaveis_flex[i:i+3]):
        with col:
            st.plotly_chart(gauge(dados.get(var), nome, min_v, max_v), use_container_width=True)

    st.markdown("")

st.markdown("---")

# -----------------------
# Z-SCORE
# -----------------------
st.subheader("Z-score")

fig = go.Figure()

fig.add_trace(go.Scatterpolar(
    r=[
        safe(dados.get("z_flex_q")),
        safe(dados.get("Z_iqt")),
        safe(dados.get("Z_rot_ex")),
        safe(dados.get("Z_rot_in")),
        safe(dados.get("Z_ilp")),
        safe(dados.get("Z_reto_femo")),
        safe(dados.get("Z_dorsi")),
        safe(dados.get("Z_adu"))
    ],
    theta=[
        "Flex Q","IQT","Rot Ext","Rot Int",
        "Ilio","Reto Fem","Dorsi","Adutor"
    ],
    fill='toself',
    line=dict(color="red")
))

fig.update_layout(height=400)

st.plotly_chart(fig, use_container_width=True)

# -----------------------
# SHT
# -----------------------
st.subheader("SHT")

col1, col2, col3 = st.columns(3)

col1.metric("SHT D", safe(dados.get("SHT_direita")))
col2.metric("SHT E", safe(dados.get("SHT_esquerda")))
col3.metric("% SHT", format_percent(dados.get("%_SHT")))

st.markdown("---")

# -----------------------
# LESÕES (FILTRADA)
# -----------------------
st.subheader("Lesões")

lesoes = df_lesoes[df_lesoes["Nome"] == atleta]

# remover colunas indesejadas
colunas_remover = [
    "Idade", "Posição", "Exame_de_imagem",
    "Data_da_cirurgia", "Tempo_de_lesão",
    "Prognostico", "Status"
]

lesoes = lesoes.drop(columns=[c for c in colunas_remover if c in lesoes.columns], errors="ignore")

# remover primeira coluna se for índice/lixo
lesoes = lesoes.iloc[:, 1:] if lesoes.shape[1] > 1 else lesoes

st.dataframe(lesoes)