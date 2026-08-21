import os

import streamlit as st
import pandas as pd
import plotly.graph_objects as go

# -----------------------------------------------------------------------
# PALETA (sem azul — cores do clube: vermelho, preto, branco, cinza neutro)
# -----------------------------------------------------------------------
COR_PRIMARIA = "#C8102E"       # vermelho — barra do gauge, banner, destaques
COR_TEXTO = "#0B0B0B"          # texto principal
COR_TEXTO_SECUNDARIO = "#52514E"
COR_MUTED = "#898781"          # texto auxiliar (ex: variação vs. avaliação anterior)
COR_GRADE = "#E1E0D9"          # linhas de grade
COR_EIXO = "#C3C2B7"           # eixo / contorno
COR_SUPERFICIE = "#FCFCFB"     # fundo dos gráficos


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

# CSS leve só para espaçamento dos cartões (não depende de estrutura interna
# do Streamlit, então não quebra em atualizações de versão).
st.markdown(
    f"""
    <style>
        div[data-testid="stVerticalBlockBorderWrapper"] {{
            padding: 0.4rem 0.2rem;
        }}
        .banner-atleta {{
            background-color: {COR_PRIMARIA};
            color: white;
            padding: 1.2rem 1.6rem;
            border-radius: 14px;
        }}
        .banner-atleta h1 {{
            margin: 0;
            color: white;
            font-size: 1.8rem;
        }}
        .banner-atleta p {{
            margin: 0.2rem 0 0 0;
            color: rgba(255,255,255,0.88);
        }}
    </style>
    """,
    unsafe_allow_html=True,
)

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


def variacao_percentual(valor_atual, valor_anterior):
    """Retorna a variação percentual formatada em relação à avaliação
    anterior, ou None se não houver base de comparação."""
    if valor_anterior is None:
        return None

    anterior = safe(valor_anterior)
    if anterior == 0:
        return None

    atual = safe(valor_atual)
    variacao = (atual - anterior) / abs(anterior) * 100
    return variacao


def gauge(valor, titulo, min_val=0, max_val=100, valor_anterior=None):

    val = safe(valor)

    indicator_kwargs = dict(
        mode="gauge+number",
        value=val,
        number={'font': {'size': 28, 'color': COR_TEXTO}},
        title={'text': f"<b>{titulo}</b>", 'font': {'size': 15, 'color': COR_TEXTO_SECUNDARIO}},
        gauge={
            'axis': {'range': [min_val, max_val], 'tickcolor': COR_EIXO, 'tickfont': {'color': COR_MUTED, 'size': 10}},
            'bar': {'color': COR_PRIMARIA, 'thickness': 0.75},
            'bgcolor': COR_SUPERFICIE,
            'borderwidth': 1,
            'bordercolor': COR_EIXO,
        }
    )

    variacao = variacao_percentual(val, valor_anterior)
    if variacao is not None:
        indicator_kwargs['mode'] = "gauge+number+delta"
        indicator_kwargs['delta'] = {
            'reference': safe(valor_anterior),
            'relative': True,
            'valueformat': '.1%',
            'increasing': {'color': COR_MUTED},
            'decreasing': {'color': COR_MUTED},
            'font': {'size': 13},
        }

    fig = go.Figure(go.Indicator(**indicator_kwargs))
    fig.update_layout(
        height=230,
        margin=dict(l=10, r=10, t=50, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(color=COR_TEXTO),
    )
    return fig


def render_gauges(variaveis, n_cols):
    """Desenha uma grade de gauges, n_cols por linha, incluindo a variação
    percentual (número menor e mais claro) em relação à avaliação anterior
    do mesmo atleta, quando existir.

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

            valor_anterior = dados_anteriores.get(var) if dados_anteriores is not None else None

            with col:
                st.plotly_chart(
                    gauge(dados.get(var), nome, min_v, max_v, valor_anterior),
                    use_container_width=True,
                )


def obter_avaliacao_anterior(df_atleta, ano, av):
    """Retorna a linha da avaliação imediatamente anterior à selecionada,
    para o mesmo atleta, ou None se essa for a primeira avaliação
    registrada."""
    historico = df_atleta.sort_values(by=["Ano", "Av"]).reset_index(drop=True)
    posicao = historico.index[(historico["Ano"] == ano) & (historico["Av"] == av)]

    if len(posicao) == 0 or posicao[0] == 0:
        return None

    return historico.iloc[posicao[0] - 1]


def mostrar_imagem(atleta):
    foto = df_fotos[df_fotos["Nome"] == atleta]
    if not foto.empty and "imagem" in foto.columns:
        img = foto["imagem"].values[0]
        if isinstance(img, str) and img.startswith("http"):
            st.image(img, width=120)


# -----------------------
# FILTROS
# -----------------------
st.sidebar.title("🔴 Dashboard Atletas")
st.sidebar.markdown("---")
st.sidebar.subheader("Filtros")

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
dados_anteriores = obter_avaliacao_anterior(df_atleta, ano, av)

# -----------------------
# HEADER
# -----------------------
col1, col2 = st.columns([1, 5])

with col1:
    mostrar_imagem(atleta)

with col2:
    if dados_anteriores is not None:
        comparativo = f"Comparando com Ano {dados_anteriores['Ano']} · Avaliação {dados_anteriores['Av']}"
    else:
        comparativo = "Primeira avaliação registrada — sem histórico para comparar"

    st.markdown(
        f"""
        <div class="banner-atleta">
            <h1>{atleta}</h1>
            <p>Ano {ano} · Avaliação {av}</p>
            <p style="font-size:0.85rem;">{comparativo}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

st.write("")

# -----------------------
# ABAS
# -----------------------
aba_mobilidade, aba_flexibilidade, aba_zscore, aba_lesoes = st.tabs(
    ["Mobilidade", "Flexibilidade", "Z-score & SHT", "Lesões"]
)

# -----------------------
# MOBILIDADE
# -----------------------
with aba_mobilidade:
    with st.container(border=True):
        st.caption("Os números menores e mais claros indicam a variação percentual em relação à avaliação anterior.")

        variaveis_mob = [
            ("Rot_externa_direita", "Rot Ext D"),
            ("Rot_externa_esquerda", "Rot Ext E"),
            ("Rot_interna_direita", "Rot Int D"),
            ("Rot_interna_esquerda", "Rot Int E"),
        ]

        render_gauges(variaveis_mob, n_cols=4)

# -----------------------
# FLEXIBILIDADE
# -----------------------
with aba_flexibilidade:
    with st.container(border=True):
        st.caption("Os números menores e mais claros indicam a variação percentual em relação à avaliação anterior.")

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

# -----------------------
# Z-SCORE & SHT
# -----------------------
with aba_zscore:
    col_radar, col_sht = st.columns([3, 2])

    with col_radar:
        with st.container(border=True):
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
                line=dict(color=COR_PRIMARIA),
                fillcolor="rgba(200, 16, 46, 0.25)",
            ))

            fig.update_layout(
                height=420,
                paper_bgcolor="rgba(0,0,0,0)",
                font=dict(color=COR_TEXTO),
                polar=dict(
                    bgcolor=COR_SUPERFICIE,
                    radialaxis=dict(gridcolor=COR_GRADE, linecolor=COR_GRADE, color=COR_MUTED),
                    angularaxis=dict(gridcolor=COR_GRADE, linecolor=COR_GRADE, color=COR_TEXTO_SECUNDARIO),
                ),
            )

            st.plotly_chart(fig, use_container_width=True)

    with col_sht:
        with st.container(border=True):
            st.subheader("SHT")

            sht_d = safe(dados.get("SHT_direita"))
            sht_e = safe(dados.get("SHT_esquerda"))
            pct_sht = dados.get("%_SHT")

            delta_sht_d = None
            delta_sht_e = None
            if dados_anteriores is not None:
                var_d = variacao_percentual(sht_d, dados_anteriores.get("SHT_direita"))
                var_e = variacao_percentual(sht_e, dados_anteriores.get("SHT_esquerda"))
                delta_sht_d = f"{var_d:+.1f}%" if var_d is not None else None
                delta_sht_e = f"{var_e:+.1f}%" if var_e is not None else None

            st.metric("SHT D", sht_d, delta=delta_sht_d)
            st.metric("SHT E", sht_e, delta=delta_sht_e)
            st.metric("% SHT", format_percent(pct_sht))

# -----------------------
# LESÕES
# -----------------------
with aba_lesoes:
    with st.container(border=True):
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
