
import io
import os
import re
import unicodedata
import urllib.request
from datetime import datetime
 
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from fpdf import FPDF
from PIL import Image
 
# -----------------------------------------------------------------------
# PALETA (sem azul — cores do clube: vermelho, preto, branco, cinza neutro)
# -----------------------------------------------------------------------
COR_PRIMARIA = "#C8102E"       # vermelho — barra do gauge, banner, destaques
COR_PRIMARIA_RGB = (200, 16, 46)
COR_TEXTO = "#0B0B0B"          # texto principal
COR_TEXTO_SECUNDARIO = "#52514E"
COR_MUTED = "#898781"          # texto auxiliar (ex: variação vs. avaliação anterior)
COR_GRADE = "#E1E0D9"          # linhas de grade
COR_EIXO = "#C3C2B7"           # eixo / contorno
COR_SUPERFICIE = "#FCFCFB"     # fundo dos gráficos
 
NOME_APP = "Sport Club Internacional: Avaliação Fisioterapêutica"
 
# Coloque o escudo do clube (PNG, fundo transparente de preferência) neste
# caminho dentro do repositório para ele aparecer na barra lateral, no
# cabeçalho e no PDF. Sem o arquivo, o app funciona normalmente, só sem a
# imagem do escudo.
LOGO_PATH = "assets/escudo.png"
 
# -----------------------
# LOGIN
# -----------------------
# As credenciais NÃO ficam mais escritas no código. Elas são lidas de
# variáveis de ambiente (DASHBOARD_USER / DASHBOARD_PASSWORD).
#
# No Render: Dashboard do serviço -> Environment -> Add Environment Variable
#   DASHBOARD_USER = fisiointer
#   DASHBOARD_PASSWORD = <sua senha>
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
 
 
st.set_page_config(layout="wide", page_title=NOME_APP, page_icon="🔴")
 
# CSS leve só para espaçamento dos cartões (não depende de estrutura interna
# do Streamlit, então não quebra em atualizações de versão).
st.markdown(
    f"""
    <style>
        div[data-testid="stVerticalBlockBorderWrapper"] {{
            padding: 0.4rem 0.2rem;
        }}
 
        /* Banner vermelho do cabeçalho: o nome do atleta e os filtros de
           Ano/Avaliação ficam dentro dele, como seletores de verdade —
           não é mais texto estático nem uma barra lateral retrátil. */
        .st-key-banner-atleta {{
            background-color: {COR_PRIMARIA};
            padding: 1rem 1.4rem 1.2rem 1.4rem;
            border-radius: 14px;
        }}
        .st-key-banner-atleta [data-testid="stWidgetLabel"] p {{
            color: rgba(255,255,255,0.85);
            font-size: 0.78rem;
        }}
        .st-key-banner-atleta [data-testid="stCaptionContainer"] {{
            color: rgba(255,255,255,0.85);
        }}
        .st-key-select-atleta div[data-baseweb="select"] {{
            font-size: 1.15rem;
            font-weight: 700;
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
 
 
MESES_PT = {
    "janeiro": 1, "fevereiro": 2, "marco": 3, "abril": 4, "maio": 5, "junho": 6,
    "julho": 7, "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12,
}
 
 
def _remover_acentos(texto):
    texto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in texto if not unicodedata.combining(c))
 
 
def ano_para_ordem(valor):
    """Converte um valor da coluna 'Ano' em uma chave numérica ordenável
    cronologicamente. A planilha usa rótulos como 'junho-25', 'janeiro-26'
    (mês + ano), então ordenar como texto puro dá errado: 'dezembro-26'
    viria antes de 'junho-25' em ordem alfabética. Aqui convertemos para
    (ano completo * 12 + número do mês), o que ordena certo mesmo quando
    o ano "reinicia" a contagem de avaliação (Av1, Av2, Av3...) a cada
    ano civil."""
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return 0
 
    texto = _remover_acentos(str(valor).strip().lower())
 
    for nome_mes, numero_mes in MESES_PT.items():
        if texto.startswith(nome_mes):
            digitos = "".join(c for c in texto if c.isdigit())
            if digitos:
                ano_2d = int(digitos[-2:])
                ano_completo = 2000 + ano_2d if ano_2d < 100 else ano_2d
                return ano_completo * 12 + numero_mes
 
    # a coluna não segue o padrão "mês-ano" (ex: já é um ano puro, tipo
    # 2025) — tenta converter direto para número; se não der, ordena como
    # texto mesmo, pra não quebrar o app.
    try:
        return float(texto.replace(",", "."))
    except ValueError:
        return texto
 
 
def av_para_ordem(valor):
    """Extrai o número da avaliação (ex: 'Av 3' -> 3) para ordenar
    corretamente mesmo com formatação em texto."""
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return 0
 
    texto = str(valor)
    digitos = "".join(c for c in texto if c.isdigit())
 
    if digitos:
        return int(digitos)
 
    return texto
 
 
def variacao_percentual(valor_atual, valor_anterior):
    """Retorna a variação percentual em relação à avaliação anterior,
    ou None se não houver base de comparação."""
    if valor_anterior is None:
        return None
 
    anterior = safe(valor_anterior)
    if anterior == 0:
        return None
 
    atual = safe(valor_atual)
    return (atual - anterior) / abs(anterior) * 100
 
 
def gauge(valor, titulo, min_val=0, max_val=100, valor_anterior=None):
 
    val = safe(valor)
 
    indicator_kwargs = dict(
        mode="gauge+number",
        value=val,
        number={'font': {'size': 30, 'color': COR_TEXTO}},
        title={'text': f"<b>{titulo}</b>", 'font': {'size': 16, 'color': COR_TEXTO_SECUNDARIO}},
        gauge={
            'axis': {
                'range': [min_val, max_val],
                'tickcolor': COR_EIXO,
                'tickfont': {'color': COR_MUTED, 'size': 11},
            },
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
            'font': {'size': 15},
        }
 
    fig = go.Figure(go.Indicator(**indicator_kwargs))
    # Altura e margens generosas: o número + a variação % ficam empilhados
    # logo abaixo do arco do gauge, e a etiqueta "100" no fim do eixo
    # precisa de espaço na lateral para não ser cortada.
    fig.update_layout(
        height=300,
        margin=dict(l=30, r=30, t=55, b=45),
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(color=COR_TEXTO),
    )
    return fig
 
 
def montar_gauges(variaveis):
    """Cria as figuras de gauge (valor + variação % vs. avaliação anterior)
    para uma lista de variáveis. Retorna [(nome, fig), ...] — usado tanto
    para exibir na tela quanto para montar o PDF, garantindo que o PDF
    mostre exatamente os mesmos gráficos do site."""
    figuras = []
 
    for item in variaveis:
        if len(item) == 4:
            var, nome, min_v, max_v = item
        else:
            var, nome = item
            min_v, max_v = 0, 100
 
        valor_anterior = dados_anteriores.get(var) if dados_anteriores is not None else None
        figuras.append((nome, gauge(dados.get(var), nome, min_v, max_v, valor_anterior)))
 
    return figuras
 
 
def render_gauges(figuras, n_cols):
    """Desenha uma grade de gauges já prontos, n_cols por linha."""
    for i in range(0, len(figuras), n_cols):
        cols = st.columns(n_cols)
        linha = figuras[i:i + n_cols]
 
        for col, (nome, fig) in zip(cols, linha):
            with col:
                st.plotly_chart(fig, use_container_width=True)
 
 
def obter_avaliacao_anterior(df_atleta, ano, av):
    """Retorna a linha da avaliação imediatamente anterior à selecionada,
    para o mesmo atleta, ou None se essa for a primeira avaliação
    registrada.
 
    A ordenação usa ano_para_ordem/av_para_ordem (não os valores brutos de
    'Ano'/'Av') porque a coluna 'Ano' guarda rótulos tipo 'junho-25',
    'janeiro-26' — ordenar isso como texto dá resultado errado."""
    historico = df_atleta.copy()
    historico["_ordem_ano"] = historico["Ano"].apply(ano_para_ordem)
    historico["_ordem_av"] = historico["Av"].apply(av_para_ordem)
    historico = historico.sort_values(by=["_ordem_ano", "_ordem_av"]).reset_index(drop=True)
 
    ordem_ano_sel = ano_para_ordem(ano)
    ordem_av_sel = av_para_ordem(av)
    posicao = historico.index[
        (historico["_ordem_ano"] == ordem_ano_sel) & (historico["_ordem_av"] == ordem_av_sel)
    ]
 
    if len(posicao) == 0 or posicao[0] == 0:
        return None
 
    return historico.iloc[posicao[0] - 1]
 
 
def obter_url_foto(atleta):
    """Retorna a URL da foto do atleta cadastrada na planilha, ou None."""
    foto = df_fotos[df_fotos["Nome"] == atleta]
    if not foto.empty and "imagem" in foto.columns:
        img = foto["imagem"].values[0]
        if isinstance(img, str) and img.startswith("http"):
            return img
    return None
 
 
def mostrar_imagem(atleta):
    url = obter_url_foto(atleta)
    if url:
        st.image(url, width=120)
 
 
# -----------------------
# RELATÓRIO EM PDF (usa as mesmas figuras mostradas na tela)
# -----------------------
def _adicionar_grade_imagens(pdf, figuras, n_cols=2, largura_px=560, altura_px=340, escala=2):
    margem = 12
    gap = 6
    largura_util = 210 - 2 * margem
    largura_mm = (largura_util - gap * (n_cols - 1)) / n_cols
    altura_mm = largura_mm * (altura_px / largura_px)
 
    x0 = margem
    x = x0
    y = pdf.get_y()
 
    for idx, (_, fig) in enumerate(figuras):
        if y + altura_mm > 280:
            pdf.add_page()
            y = 15
 
        png = fig.to_image(format="png", width=largura_px, height=altura_px, scale=escala)
        pdf.image(io.BytesIO(png), x=x, y=y, w=largura_mm)
 
        if (idx + 1) % n_cols == 0:
            x = x0
            y += altura_mm
        else:
            x += largura_mm + gap
 
    if len(figuras) % n_cols != 0:
        y += altura_mm
 
    pdf.set_y(y + 4)
 
 
def _baixar_imagem_bytes(url, timeout=6):
    """Baixa uma imagem de uma URL pra usar no PDF. Retorna None (em vez de
    quebrar o relatório) se a foto não puder ser baixada por qualquer
    motivo — rede instável, link quebrado, etc."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return resp.read()
    except Exception:
        return None
 
 
def gerar_pdf(atleta, ano, av, dados, dados_anteriores, figuras_mob, figuras_flex, fig_radar, lesoes_df):
 
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
 
    # Banner de cabeçalho, no mesmo estilo do site
    pdf.set_fill_color(*COR_PRIMARIA_RGB)
    pdf.rect(0, 0, 210, 32, style="F")
 
    if os.path.exists(LOGO_PATH):
        pdf.image(LOGO_PATH, x=8, y=3, h=26)
        texto_x = 38
    else:
        texto_x = 10
 
    # foto do atleta, alinhada à direita do banner
    url_foto = obter_url_foto(atleta)
    if url_foto:
        foto_bytes = _baixar_imagem_bytes(url_foto)
        if foto_bytes:
            try:
                img_pil = Image.open(io.BytesIO(foto_bytes))
                altura_foto = 26
                largura_foto = altura_foto * (img_pil.width / img_pil.height)
                pdf.image(io.BytesIO(foto_bytes), x=210 - 8 - largura_foto, y=3, h=altura_foto)
            except Exception:
                pass
 
    pdf.set_xy(texto_x, 8)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 8, atleta, ln=True)
    pdf.set_x(texto_x)
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 6, f"Ano {ano}  |  Avaliacao {av}", ln=True)
    pdf.set_x(texto_x)
    pdf.set_font("Helvetica", "", 9)
    gerado_em = f"Relatorio gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')}"
    pdf.cell(0, 5, gerado_em, ln=True)
 
    pdf.set_text_color(0, 0, 0)
    pdf.set_y(38)
 
    def titulo_secao(texto):
        pdf.set_font("Helvetica", "B", 13)
        pdf.set_text_color(*COR_PRIMARIA_RGB)
        pdf.cell(0, 9, texto, ln=True)
        pdf.set_text_color(0, 0, 0)
 
    titulo_secao("Mobilidade")
    _adicionar_grade_imagens(pdf, figuras_mob, n_cols=2)
 
    titulo_secao("Flexibilidade")
    _adicionar_grade_imagens(pdf, figuras_flex, n_cols=2)
 
    titulo_secao("Z-score")
    png_radar = fig_radar.to_image(format="png", width=520, height=420, scale=2)
    largura_mm = 110
    altura_mm = largura_mm * (420 / 520)
    if pdf.get_y() + altura_mm > 280:
        pdf.add_page()
    pdf.image(io.BytesIO(png_radar), x=(210 - largura_mm) / 2, w=largura_mm)
    pdf.set_y(pdf.get_y() + altura_mm + 6)
 
    titulo_secao("SHT")
    pdf.set_font("Helvetica", "", 11)
 
    def linha_variacao(nome, var):
        valor = safe(dados.get(var))
        anterior = dados_anteriores.get(var) if dados_anteriores is not None else None
        variacao = variacao_percentual(valor, anterior)
        texto = f"{nome}: {valor:.1f}"
        if variacao is not None:
            texto += f"   ({variacao:+.1f}% vs. avaliacao anterior)"
        return texto
 
    pdf.cell(0, 7, linha_variacao("SHT Direita", "SHT_direita"), ln=True)
    pdf.cell(0, 7, linha_variacao("SHT Esquerda", "SHT_esquerda"), ln=True)
    pdf.cell(0, 7, f"% SHT: {format_percent(dados.get('%_SHT'))}", ln=True)
    pdf.ln(4)
 
    _tabela_lesoes_pdf(pdf, lesoes_df, titulo_secao)
 
    return bytes(pdf.output())
 
 
def _tabela_lesoes_pdf(pdf, lesoes_df, titulo_secao):
    """Desenha a tabela de Lesões numa página em paisagem (mais larga),
    com a largura de cada coluna calculada a partir do próprio conteúdo,
    para caber tudo numa única linha sem sobrepor texto."""
 
    if lesoes_df.empty:
        titulo_secao("Lesoes")
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, "Nenhuma lesao registrada para esse atleta.", ln=True)
        return
 
    margem = 12
    pdf.add_page(orientation="L")
    pdf.set_xy(margem, 15)
 
    titulo_secao("Lesoes")
    pdf.set_x(margem)
 
    colunas = list(lesoes_df.columns)
    rotulos = {c: c.replace("_", " ") for c in colunas}
 
    fonte_tabela = 8
    padding = 4
    pdf.set_font("Helvetica", "B", fonte_tabela)
 
    largura_disponivel = pdf.w - 2 * margem
 
    larguras = []
    for c in colunas:
        maior = pdf.get_string_width(rotulos[c])
        for valor in lesoes_df[c]:
            texto = "" if pd.isna(valor) else str(valor)
            maior = max(maior, pdf.get_string_width(texto))
        larguras.append(maior + padding)
 
    total = sum(larguras)
    if total > largura_disponivel:
        fator = largura_disponivel / total
        larguras = [w * fator for w in larguras]
        fonte_tabela = max(6, fonte_tabela * fator)
 
    pdf.set_font("Helvetica", "B", fonte_tabela)
    pdf.set_fill_color(*COR_PRIMARIA_RGB)
    pdf.set_text_color(255, 255, 255)
    for c, w in zip(colunas, larguras):
        pdf.cell(w, 8, rotulos[c], border=1, align="C", fill=True)
    pdf.ln()
 
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Helvetica", "", fonte_tabela)
    for _, row in lesoes_df.iterrows():
        pdf.set_x(margem)
        for c, w in zip(colunas, larguras):
            valor = "" if pd.isna(row[c]) else str(row[c])
            pdf.cell(w, 7, valor, border=1)
        pdf.ln()
 
 
# -----------------------
# CABEÇALHO DO APP (logo + nome — fixo no topo, não é barra lateral)
# -----------------------
col_logo, col_nome_app = st.columns([1, 5])
 
with col_logo:
    if os.path.exists(LOGO_PATH):
        st.image(LOGO_PATH, width=130)
 
with col_nome_app:
    st.markdown(
        f"<div style='display:flex; align-items:center; height:130px;'>"
        f"<h1 style='margin:0; font-size:2.3rem; line-height:1.15;'>{NOME_APP}</h1>"
        f"</div>",
        unsafe_allow_html=True,
    )
 
# -----------------------
# BANNER / FILTROS
# -----------------------
# O nome do atleta, o ano e a avaliação são escolhidos direto aqui, dentro
# do próprio banner — sem barra lateral retrátil.
with st.container(key="banner-atleta"):
 
    col_foto, col_selects = st.columns([1, 5])
 
    with col_selects:
        col_atleta, col_ano, col_av = st.columns([3, 1, 1])
 
        with col_atleta:
            with st.container(key="select-atleta"):
                atleta = st.selectbox(
                    "Atleta",
                    df_avaliacao["Nome"].dropna().unique(),
                )
 
        df_atleta = df_avaliacao[df_avaliacao["Nome"] == atleta]
 
        with col_ano:
            ano = st.selectbox(
                "Ano",
                sorted(df_atleta["Ano"].dropna().unique(), key=ano_para_ordem),
            )
 
        df_ano = df_atleta[df_atleta["Ano"] == ano]
 
        with col_av:
            av = st.selectbox(
                "Avaliação",
                sorted(df_ano["Av"].dropna().unique(), key=av_para_ordem),
            )
 
    with col_foto:
        mostrar_imagem(atleta)
 
    dados_filtrados = df_ano[df_ano["Av"] == av]
 
    if dados_filtrados.empty:
        st.warning("Não há dados para essa combinação de Atleta / Ano / Avaliação.")
        st.stop()
 
    dados = dados_filtrados.iloc[0]
    dados_anteriores = obter_avaliacao_anterior(df_atleta, ano, av)
 
    if dados_anteriores is not None:
        comparativo = f"Comparando com Ano {dados_anteriores['Ano']} · Avaliação {dados_anteriores['Av']}"
    else:
        comparativo = "Primeira avaliação registrada — sem histórico para comparar"
 
    st.caption(comparativo)
 
st.write("")
 
# -----------------------
# VARIÁVEIS
# -----------------------
variaveis_mob = [
    ("Rot_externa_direita", "Rot Ext D"),
    ("Rot_externa_esquerda", "Rot Ext E"),
    ("Rot_interna_direita", "Rot Int D"),
    ("Rot_interna_esquerda", "Rot Int E"),
]
 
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
 
# figuras dos gauges — geradas uma única vez e reaproveitadas na tela e no PDF
figuras_mob = montar_gauges(variaveis_mob)
figuras_flex = montar_gauges(variaveis_flex)
 
# tabela de lesões filtrada (usada na tela e no PDF)
lesoes = df_lesoes[df_lesoes["Nome"] == atleta]
 
colunas_remover = [
    "Idade", "Posição", "Exame_de_imagem",
    "Data_da_cirurgia", "Tempo_de_lesão",
    "Prognostico", "Status",
    "Modo_de_inicio", "Modo_de_início",
]
 
lesoes = lesoes.drop(columns=[c for c in colunas_remover if c in lesoes.columns], errors="ignore")
lesoes = lesoes.iloc[:, 1:] if lesoes.shape[1] > 1 else lesoes
 
# -----------------------
# Z-SCORE (figura criada aqui para poder ser reaproveitada no PDF)
# -----------------------
fig_radar = go.Figure()
 
fig_radar.add_trace(go.Scatterpolar(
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
 
fig_radar.update_layout(
    height=420,
    paper_bgcolor="rgba(0,0,0,0)",
    font=dict(color=COR_TEXTO),
    polar=dict(
        bgcolor=COR_SUPERFICIE,
        radialaxis=dict(
            showticklabels=False,
            ticks="",
            gridcolor=COR_GRADE,
            linecolor=COR_GRADE,
        ),
        angularaxis=dict(gridcolor=COR_GRADE, linecolor=COR_GRADE, color=COR_TEXTO_SECUNDARIO),
    ),
)
 
# O PDF só é gerado quando o usuário pede — gerar automaticamente a cada
# troca de filtro deixava a navegação lenta (cada geração exporta ~20
# imagens via kaleido, o que também pesa na memória do servidor).
chave_relatorio_atual = f"{atleta}|{ano}|{av}"
 
if "pdf_bytes" not in st.session_state:
    st.session_state.pdf_bytes = None
    st.session_state.pdf_chave = None
 
if st.button("📄 Gerar relatório em PDF"):
    with st.spinner("Gerando relatório em PDF..."):
        st.session_state.pdf_bytes = gerar_pdf(
            atleta, ano, av, dados, dados_anteriores,
            figuras_mob, figuras_flex, fig_radar, lesoes,
        )
        st.session_state.pdf_chave = chave_relatorio_atual
 
if st.session_state.pdf_bytes is not None and st.session_state.pdf_chave == chave_relatorio_atual:
    st.download_button(
        label="⬇️ Baixar relatório em PDF",
        data=st.session_state.pdf_bytes,
        file_name=f"{atleta.replace(' ', '_')}_{ano}_{av}.pdf",
        mime="application/pdf",
    )
elif st.session_state.pdf_bytes is not None:
    st.caption("O filtro mudou desde o último relatório gerado — clique em \"Gerar relatório em PDF\" de novo para atualizar.")
 
st.markdown("---")
 
# -----------------------
# MOBILIDADE
# -----------------------
st.subheader("Mobilidade")
 
with st.container(border=True):
    st.caption("O número menor e mais claro ao lado do valor é a variação percentual em relação à avaliação anterior.")
    render_gauges(figuras_mob, n_cols=2)
 
st.markdown("---")
 
# -----------------------
# FLEXIBILIDADE
# -----------------------
st.subheader("Flexibilidade")
 
with st.container(border=True):
    st.caption("O número menor e mais claro ao lado do valor é a variação percentual em relação à avaliação anterior.")
    render_gauges(figuras_flex, n_cols=2)
 
st.markdown("---")
 
# -----------------------
# Z-SCORE & SHT
# -----------------------
col_radar, col_sht = st.columns([3, 2])
 
with col_radar:
    st.subheader("Z-score")
    with st.container(border=True):
        st.plotly_chart(fig_radar, use_container_width=True)
 
with col_sht:
    st.subheader("SHT")
    with st.container(border=True):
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
 
st.markdown("---")
 
# -----------------------
# LESÕES
# -----------------------
st.subheader("Lesões")
 
with st.container(border=True):
    if lesoes.empty:
        st.info("Nenhuma lesão registrada para esse atleta.")
    else:
        st.dataframe(lesoes, use_container_width=True)
 
