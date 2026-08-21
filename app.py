import os

import streamlit as st
import pandas as pd
import plotly.graph_objects as go

# -----------------------
# LOGIN
# -----------------------
# As credenciais NÃO ficam mais escritas no código. Elas são lidas de
# variáveis de ambiente (DASHBOARD_USER / DASHBOARD_PASSWORD).
#
# No Render: Dashboard do serviço -> Environment -> Add Environment Variable
#   DASHBOARD_USER = fisiointer
#   DASHBOARD_PASSWORD = <defina uma senha nova, essa antiga foi exposta no GitHub>
#
# Para rodar localmente, defina as mesmas variáveis no terminal antes de
# iniciar o Streamlit, por exemplo:
#   export DASHBOARD_USER=fisiointer
#   export DASHBOARD_PASSWORD=minha_senha
#   streamlit run app.py


def get_credentials():
    user = os.environ.get("DASHBOARD_USER")
    password = os.environ.get("DASHBOARD_PASSWORD")
    return user, password


def check_login():

    if "logged" not in st.session_state:
        st.session_state.logged = False

    if not st.session_state.logged:

        st.title("🔒 Login")

        expected_user, expected_password = get_credentials()

        if not expected_user or not expected_password:
            st.error(
                "Login não configurado: defina as variáveis de ambiente "
                "DASHBOARD_USER e DASHBOARD_PASSWORD (no Render, em "
                "Environment)."
            )
            st.stop()

        user = st.text_input("Usuário")
        pwd = st.text_input("Senha", type="password")

        if st.button("Entrar"):
            if user == expected_user and pwd == expected_password:
                st.session_state.logged = True
                st.rerun()
            else:
                st.error("Usuário ou senha incorretos")

        st.stop()


check_login()


st.set_page_config(layout="wide", page_title="Dashboard Atletas", page_icon="🦵")

# -----------------------
# LOAD DATA
# -----------------------
SHEET_ID_AVALIACAO = "1zpJVSqzEvqaYpuQas_7ShW6qqx53i70KrCWr_4v9bdQ"
SHEET_ID_FOTOS = "1l5SONJ2sQuY9mwTAAWPtZ6JO3CnGNY-SAQ1CLrpw2Xs"
SHEET_ID_LESOES = "1iNLQIejI0KZMqJyCKIvVSboED-sV1chaaRYyAF1mK08"


@st.cache_data(ttl=300)
def load_data():

    def load(sheet_id, nome_planilha):
        url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:csv"
        try:
            df = pd.read_csv(url)
        except Exception as e:
            st.error(
                f"Não foi possível carregar a planilha '{nome_planilha}'. "
                f"Verifique sua conexão ou se a planilha ainda está "
                f"compartilhada como 'qualquer pessoa com o link pode ver'."
                f"\n\nDetalhe técnico: {e}"
            )
            st.stop()

        return df.loc[:, ~df.columns.str.contains("Unnamed")]

    df_avaliacao = load(SHEET_ID_AVALIACAO, "Avaliação")
    df_fotos = load(SHEET_ID_FOTOS, "Fotos")
    df_lesoes = load(SHEET_ID_LESOES, "Lesões")

    colunas_obrigatorias = {
        "Avaliação": (df_avaliacao, ["Nome", "Ano", "Av"]),
        "Fotos": (df_fotos, ["Nome"]),
        "Lesões": (df_lesoes, ["Nome"]),
    }

    for nome_planilha, (df, colunas) in colunas_obrigatorias.items():
        faltando = [c for c in colunas if c not in df.columns]
        if faltando:
            st.error(
                f"A planilha '{nome_planilha}' está sem a(s) coluna(s) "
                f"esperada(s): {', '.join(faltando)}. Verifique se o "
                f"cabeçalho da planilha não foi renomeado ou movido."
            )
            st.stop()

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
    except Exception:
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


def render_gauges(variaveis, n_cols):
    """Desenha uma grade de gauges, n_cols por linha.

    Cada item de `variaveis` é (coluna_dados, rótulo) ou
    (coluna_dados, rótulo, min, max).
    """
    for i in range(0, len(variaveis), n_cols):
        cols = st.columns(n_cols)
        linha = variaveis[i:i + n_cols]

        for col, item in zip(cols, linha):
            if len(item) == 4:
                var, nome, min_v, max_v = item
            else:
                var, nome = item
                min_v, max_v = 0, 100

            with col:
                st.plotly_chart(gauge(dados.get(var), nome, min_v, max_v), use_container_width=True)


def mostrar_imagem(atleta):
    foto = df_fotos[df_fotos["Nome"] == atleta]
    if not foto.empty and "imagem" in foto.columns:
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

dados_filtrados = df_ano[df_ano["Av"] == av]

if dados_filtrados.empty:
    st.warning("Não há dados para essa combinação de Atleta / Ano / Avaliação.")
    st.stop()

dados = dados_filtrados.iloc[0]

# -----------------------
# HEADER
# -----------------------
col1, col2 = st.columns([1, 5])

with col1:
    mostrar_imagem(atleta)

with col2:
    st.title(atleta)
    st.caption(f"Ano: {ano} | Avaliação: {av}")

st.markdown("---")

# -----------------------
# EVOLUÇÃO DO ATLETA
# -----------------------
st.subheader("Evolução do atleta")

variaveis_evolucao = {
    "Z-score Flexão Quadril": "z_flex_q",
    "Z-score IQT": "Z_iqt",
    "Z-score Rotação Externa": "Z_rot_ex",
    "Z-score Rotação Interna": "Z_rot_in",
    "Z-score Iliopsoas": "Z_ilp",
    "Z-score Reto Femoral": "Z_reto_femo",
    "Z-score Dorsiflexão": "Z_dorsi",
    "Z-score Adutores": "Z_adu",
    "SHT Direita": "SHT_direita",
    "SHT Esquerda": "SHT_esquerda",
    "% SHT": "%_SHT",
}

variaveis_disponiveis = [
    label for label, col in variaveis_evolucao.items() if col in df_atleta.columns
]

selecionadas = st.multiselect(
    "Selecione as variáveis para acompanhar ao longo do tempo",
    options=variaveis_disponiveis,
    default=variaveis_disponiveis[:2],
)

if selecionadas and len(df_atleta) > 1:
    historico = df_atleta.copy()
    historico["Avaliação"] = historico["Ano"].astype(str) + " - " + historico["Av"].astype(str)
    historico = historico.sort_values(by=["Ano", "Av"])

    fig_evolucao = go.Figure()
    for label in selecionadas:
        coluna = variaveis_evolucao[label]
        fig_evolucao.add_trace(go.Scatter(
            x=historico["Avaliação"],
            y=historico[coluna].apply(safe),
            mode="lines+markers",
            name=label,
        ))

    fig_evolucao.update_layout(
        height=380,
        xaxis_title="Avaliação",
        yaxis_title="Valor",
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    st.plotly_chart(fig_evolucao, use_container_width=True)
elif len(df_atleta) <= 1:
    st.info("Esse atleta tem apenas uma avaliação registrada até o momento — a evolução aparecerá quando houver mais de uma.")
else:
    st.info("Selecione ao menos uma variável para visualizar a evolução.")

st.markdown("---")

# -----------------------
# MOBILIDADE
# -----------------------
st.subheader("Mobilidade")

variaveis_mob = [
    ("Rot_externa_direita", "Rot Ext D"),
    ("Rot_externa_esquerda", "Rot Ext E"),
    ("Rot_interna_direita", "Rot Int D"),
    ("Rot_interna_esquerda", "Rot Int E"),
]

render_gauges(variaveis_mob, n_cols=4)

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

render_gauges(variaveis_flex, n_cols=3)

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
        "Flex Q", "IQT", "Rot Ext", "Rot Int",
        "Ilio", "Reto Fem", "Dorsi", "Adutor"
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

if lesoes.empty:
    st.info("Nenhuma lesão registrada para esse atleta.")
else:
    st.dataframe(lesoes, use_container_width=True)
