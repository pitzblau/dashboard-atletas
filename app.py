import gc
import io
import os
import re
import textwrap
import unicodedata
import urllib.request
import zipfile
from datetime import datetime

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from fpdf import FPDF
from PIL import Image

import matplotlib
matplotlib.use("Agg")  # backend sem tela, só pra gerar imagem (leve, sem navegador)
import matplotlib.pyplot as plt
import matplotlib.patches
import numpy as np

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
COR_OK = "#6E8B5A"             # verde-oliva discreto — dentro do parâmetro
COR_FORA = "#C8102E"           # fora do parâmetro (mesmo vermelho da marca, sem azul)

def _hex_para_rgb(cor_hex):
    """'#C8102E' -> (200, 16, 46) — usado para passar cor pro fpdf, que não
    aceita hexadecimal."""
    cor_hex = cor_hex.lstrip("#")
    return tuple(int(cor_hex[i:i + 2], 16) for i in (0, 2, 4))


def _hex_para_rgba(cor_hex, alpha):
    """'#C8102E', 0.9 -> 'rgba(200,16,46,0.9)' — usado nas caixas de
    anotação do Plotly, que aceitam rgba mas não hexadecimal direto."""
    r, g, b = _hex_para_rgb(cor_hex)
    return f"rgba({r},{g},{b},{alpha})"


NOME_APP = "Sport Club Internacional: Avaliação Fisioterapêutica"
LOGO_PATH = "assets/escudo.png"
CORPO_FRENTE_PATH = "assets/corpo_frente.png"
CORPO_COSTAS_PATH = "assets/corpo_costas.png"

# -----------------------
# LOGIN
# -----------------------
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
                "DASHBOARD_USER e DASHBOARD_PASSWORD."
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
SHEET_ID_AVALIACAO = os.environ.get("SHEET_ID_AVALIACAO")
SHEET_ID_FOTOS = os.environ.get("SHEET_ID_FOTOS")
SHEET_ID_LESOES = os.environ.get("SHEET_ID_LESOES")


@st.cache_data(ttl=300)
def load_data():
    if not SHEET_ID_AVALIACAO or not SHEET_ID_FOTOS or not SHEET_ID_LESOES:
        st.error(
            "As planilhas não estão configuradas. Defina as variáveis de "
            "ambiente SHEET_ID_AVALIACAO, SHEET_ID_FOTOS e SHEET_ID_LESOES."
        )
        st.stop()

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


def _formatar_numero(v):
    """Formata um número pra exibição curta: sem casas decimais quando é
    inteiro (ex.: 38), com 1 casa quando não é (ex.: 37.5)."""
    v = safe(v)
    if v == int(v):
        return f"{int(v)}"
    return f"{v:.1f}"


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


# -----------------------
# NOTAS DE CORTE (parâmetro mínimo/máximo/faixa de cada teste)
# -----------------------
# tipo "min"   -> o atleta precisa atingir ESSE VALOR OU MAIS para estar bem.
# tipo "max"   -> o atleta precisa ficar ABAIXO desse valor para estar bem.
# tipo "faixa" -> o atleta precisa ficar DENTRO do intervalo [min, max].
NOTAS_DE_CORTE = {
    "Flexão_quadril_direita": {"tipo": "min", "valor": 120},
    "Flexão_quadril_esquerda": {"tipo": "min", "valor": 120},
    "IQT_direita": {"tipo": "min", "valor": 165},
    "IQT_esquerda": {"tipo": "min", "valor": 165},
    "Rot_interna_direita": {"tipo": "faixa", "min": 35, "max": 45},
    "Rot_interna_esquerda": {"tipo": "faixa", "min": 35, "max": 45},
    "Rot_externa_direita": {"tipo": "faixa", "min": 35, "max": 45},
    "Rot_externa_esquerda": {"tipo": "faixa", "min": 35, "max": 45},
    "Iliopsoas_direita": {"tipo": "max", "valor": 0},
    "Iliopsoas_esquerda": {"tipo": "max", "valor": 0},
    "Reto_femoral_direita": {"tipo": "min", "valor": 90},
    "Reto_femoral_esquerda": {"tipo": "min", "valor": 90},
    "Dorsiflexão_direita": {"tipo": "min", "valor": 36},
    "Dorsiflexão_esquerda": {"tipo": "min", "valor": 36},
    "Adutores_direita": {"tipo": "max", "valor": 18},
    "Adutores_esquerda": {"tipo": "max", "valor": 18},
}


# Imagens ilustrativas de cada teste (mostradas ao lado do par de gauges
# D/E correspondente, tanto na tela quanto no PDF) — a chave é o nome do
# teste SEM o sufixo "_direita"/"_esquerda". Vão sendo adicionadas aos
# poucos conforme as imagens chegam; teste sem entrada aqui simplesmente
# não mostra ilustração nenhuma (comportamento de antes).
ILUSTRACOES_TESTE = {
    "Dorsiflexão": "assets/dorsiflexao_tornozelo.png",
    "Rot_interna": "assets/rotacao_interna.png",
    "Rot_externa": "assets/rotacao_externa.png",
    "Iliopsoas": "assets/iliopsoas.png",
    "Reto_femoral": "assets/reto_femoral.png",
    "Adutores": "assets/adutores.png",
    "Flexão_quadril": "assets/flexao_quadril.png",
    "IQT": "assets/iqt.png",
}

# Nome completo de cada teste (mostrado como título do bloco) — a chave é
# o nome da variável sem o sufixo "_direita"/"_esquerda".
NOMES_TESTE = {
    "Rot_externa": "Rotação externa de quadril",
    "Rot_interna": "Rotação interna de quadril",
    "Dorsiflexão": "Dorsiflexão de tornozelo",
    "Flexão_quadril": "Flexão de quadril",
    "Adutores": "Adutores",
    "Reto_femoral": "Reto femoral",
    "IQT": "Isquiotibiais",
    "Iliopsoas": "Iliopsoas",
}


def _nome_base_teste(var):
    """Tira o sufixo '_direita'/'_esquerda' do nome da variável, pra achar
    a imagem ilustrativa do teste (que vale para os dois lados)."""
    return re.sub(r"_(direita|esquerda)$", "", var)


def dentro_do_parametro(var, valor):
    """Verifica se `valor` está dentro do parâmetro de normalidade de `var`,
    de acordo com NOTAS_DE_CORTE. Retorna None se não houver nota de corte
    cadastrada para essa variável (nesse caso não se avalia bom/ruim)."""
    corte = NOTAS_DE_CORTE.get(var)
    if corte is None:
        return None

    v = safe(valor)

    if corte["tipo"] == "min":
        return v >= corte["valor"]
    if corte["tipo"] == "max":
        return v <= corte["valor"]
    if corte["tipo"] == "faixa":
        return corte["min"] <= v <= corte["max"]

    return None


def gauge(valor, titulo, min_val=0, max_val=100, valor_anterior=None, var=None, altura=190):

    val = safe(valor)

    indicator_kwargs = dict(
        mode="gauge+number",
        value=val,
        domain={'x': [0, 1], 'y': [0, 1]},
        number={'font': {'size': 22, 'color': COR_TEXTO}},
        title={'text': f"<b>{titulo}</b>", 'font': {'size': 13, 'color': COR_TEXTO_SECUNDARIO}},
        gauge={
            'axis': {
                'range': [min_val, max_val],
                'tickcolor': COR_EIXO,
                'tickfont': {'color': COR_MUTED, 'size': 9},
            },
            'bar': {'color': COR_PRIMARIA, 'thickness': 0.75},
            'bgcolor': COR_SUPERFICIE,
            'borderwidth': 1,
            'bordercolor': COR_EIXO,
        }
    )

    # Marcação da nota de corte: uma linha grossa no ponto de corte (ou duas,
    # para o tipo "faixa") feita com uma "threshold" do próprio Plotly.
    # (Antes também havia um realce de fundo — "steps" — colorindo a zona
    # boa/ruim do arco inteiro, mas como a barra sólida do valor sempre
    # cobre esse fundo a partir do zero/início do eixo, só sobrava um
    # pedacinho de cor visível perto do início ou do fim do arco, sem
    # relação clara com o corte — por isso foi removido; a linha de corte
    # sozinha já comunica isso sem ambiguidade.)
    corte = NOTAS_DE_CORTE.get(var) if var else None
    if corte is not None:
        if corte["tipo"] == "min":
            indicator_kwargs['gauge']['threshold'] = {
                'line': {'color': COR_TEXTO, 'width': 3},
                'thickness': 0.85,
                'value': corte["valor"],
            }
        elif corte["tipo"] == "max":
            indicator_kwargs['gauge']['threshold'] = {
                'line': {'color': COR_TEXTO, 'width': 3},
                'thickness': 0.85,
                'value': corte["valor"],
            }
        elif corte["tipo"] == "faixa":
            # o recurso "threshold" do Plotly só desenha UMA linha por
            # Indicator — para mostrar as duas linhas da faixa (mínimo e
            # máximo) usamos um segundo Indicator igual, com o mesmo
            # domínio (mesma posição/tamanho exatos), mas invisível
            # (sem número, sem barra, sem fundo), só para desenhar a
            # segunda linha de corte por cima do primeiro.
            indicator_kwargs['gauge']['threshold'] = {
                'line': {'color': COR_TEXTO, 'width': 3},
                'thickness': 0.85,
                'value': corte["max"],
            }

    variacao = variacao_percentual(val, valor_anterior)

    fig = go.Figure(go.Indicator(**indicator_kwargs))

    if variacao is not None:
        # Em vez do delta nativo do Plotly (que só mostra o percentual),
        # mostramos o valor da avaliação anterior e, entre parênteses, a
        # variação percentual — ex.: "36 (+5.3%)".
        texto_comparacao = f"{_formatar_numero(valor_anterior)} ({variacao:+.1f}%)"
        fig.add_annotation(
            x=0.5, y=-0.08,
            xref="paper", yref="paper",
            xanchor="center", yanchor="middle",
            text=texto_comparacao,
            showarrow=False,
            font={'size': 11, 'color': COR_MUTED},
        )

    if corte is not None and corte["tipo"] == "faixa":
        # segundo Indicator sobreposto (mesmo domínio exato do primeiro),
        # totalmente transparente, só para desenhar a linha de corte do
        # valor MÍNIMO da faixa (a do máximo já foi desenhada acima, no
        # Indicator principal).
        fig.add_trace(go.Indicator(
            mode="gauge",
            value=val,
            domain={'x': [0, 1], 'y': [0, 1]},
            gauge={
                'axis': {'range': [min_val, max_val], 'visible': False},
                'bar': {'color': 'rgba(0,0,0,0)'},
                'bgcolor': 'rgba(0,0,0,0)',
                'borderwidth': 0,
                'threshold': {
                    'line': {'color': COR_TEXTO, 'width': 3},
                    'thickness': 0.85,
                    'value': corte["min"],
                },
            },
        ))

    # Altura/margens compactas para caber mais de um gauge por linha,
    # mantendo o número e o rótulo legíveis.
    fig.update_layout(
        height=altura,
        margin=dict(l=20, r=20, t=38, b=36),
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(color=COR_TEXTO),
    )
    return fig


def _gauge_png(valor, titulo, min_val, max_val, valor_anterior, var,
                largura_px=560, altura_px=340, dpi=130):
    """Mesma informação do gauge acima (arco, barra, linha de corte, valor
    e comparação com a avaliação anterior), mas desenhada com matplotlib em
    vez de Plotly/Kaleido — usada SÓ no PDF, porque o Kaleido precisa de um
    Chromium escondido rodando o tempo todo, e isso é o que vem estourando a
    memória do servidor no relatório em lote. O matplotlib desenha a imagem
    direto, em processo, sem abrir nenhum navegador — e libera a memória de
    verdade assim que a figura é fechada (plt.close), sem esse vazamento.
    Devolve os bytes do PNG já prontos pra embutir no PDF."""
    val = safe(valor)

    def _angulo(x):
        frac = (x - min_val) / (max_val - min_val) if max_val != min_val else 0
        frac = min(max(frac, 0), 1)
        return np.radians(180 - frac * 180)

    def _ponto(raio, ang):
        return raio * np.cos(ang), raio * np.sin(ang)

    fig = plt.figure(figsize=(largura_px / 100, altura_px / 100), dpi=dpi)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(-1.35, 1.35)
    ax.set_ylim(-0.65, 1.55)
    ax.set_aspect("equal")
    ax.axis("off")

    espessura = 0.32

    # arco de fundo (toda a faixa min→max)
    ax.add_patch(matplotlib.patches.Wedge(
        (0, 0), 1.0, 0, 180, width=espessura,
        facecolor=COR_SUPERFICIE, edgecolor=COR_EIXO, linewidth=1.1,
    ))

    # barra colorida (de min até o valor atual)
    ang_val_deg = np.degrees(_angulo(val))
    if ang_val_deg < 180:
        ax.add_patch(matplotlib.patches.Wedge(
            (0, 0), 1.0, ang_val_deg, 180, width=espessura,
            facecolor=COR_PRIMARIA, edgecolor="none",
        ))

    # ticks/rótulos do eixo
    ticks = np.linspace(min_val, max_val, 5)
    for t in ticks:
        ang = _angulo(t)
        x0, y0 = _ponto(1.0, ang)
        x1, y1 = _ponto(1.07, ang)
        ax.plot([x0, x1], [y0, y1], color=COR_EIXO, linewidth=1)
        xt, yt = _ponto(1.16, ang)
        ax.text(xt, yt, _formatar_numero(t), ha="center", va="center",
                fontsize=8, color=COR_MUTED)

    # linha(s) de corte
    corte = NOTAS_DE_CORTE.get(var) if var else None
    cortes_valores = []
    if corte is not None:
        if corte["tipo"] in ("min", "max"):
            cortes_valores.append(corte["valor"])
        elif corte["tipo"] == "faixa":
            cortes_valores.extend([corte["min"], corte["max"]])

    for cv in cortes_valores:
        if min_val <= cv <= max_val:
            ang = _angulo(cv)
            x0, y0 = _ponto(1.0 - espessura, ang)
            x1, y1 = _ponto(1.02, ang)
            ax.plot([x0, x1], [y0, y1], color=COR_TEXTO, linewidth=3.2,
                     solid_capstyle="butt")

    # título
    ax.text(0, 1.36, titulo, ha="center", va="bottom", fontsize=13,
            fontweight="bold", color=COR_TEXTO_SECUNDARIO)

    # valor atual
    ax.text(0, -0.06, _formatar_numero(val), ha="center", va="top",
            fontsize=22, color=COR_TEXTO)

    # comparação com a avaliação anterior
    variacao = variacao_percentual(val, valor_anterior)
    if variacao is not None:
        texto_comparacao = f"{_formatar_numero(valor_anterior)} ({variacao:+.1f}%)"
        ax.text(0, -0.40, texto_comparacao, ha="center", va="top",
                fontsize=11, color=COR_MUTED)

    buf = io.BytesIO()
    fig.savefig(buf, format="png", transparent=True)
    plt.close(fig)
    buf.seek(0)
    return buf.getvalue()


def _radar_png(linha_dados, largura_px=520, altura_px=420, dpi=130):
    """Versão em matplotlib do gráfico de Z-score (radar), pelo mesmo motivo
    do _gauge_png: evita o Kaleido/Chromium no relatório em lote."""
    categorias = [
        "Flex Q", "IQT", "Rot Ext", "Rot Int",
        "Ilio", "Reto Fem", "Dorsi", "Adutor",
    ]
    valores = [
        safe(linha_dados.get("z_flex_q")),
        safe(linha_dados.get("Z_iqt")),
        safe(linha_dados.get("Z_rot_ex")),
        safe(linha_dados.get("Z_rot_in")),
        safe(linha_dados.get("Z_ilp")),
        safe(linha_dados.get("Z_reto_femo")),
        safe(linha_dados.get("Z_dorsi")),
        safe(linha_dados.get("Z_adu")),
    ]

    n = len(categorias)
    angulos = np.linspace(0, 2 * np.pi, n, endpoint=False).tolist()
    valores_fechado = valores + valores[:1]
    angulos_fechado = angulos + angulos[:1]

    fig = plt.figure(figsize=(largura_px / 100, altura_px / 100), dpi=dpi)
    ax = fig.add_subplot(111, polar=True)
    fig.patch.set_alpha(0)
    ax.set_facecolor(COR_SUPERFICIE)

    ax.plot(angulos_fechado, valores_fechado, color=COR_PRIMARIA, linewidth=1.6)
    ax.fill(angulos_fechado, valores_fechado, color=COR_PRIMARIA, alpha=0.25)

    ax.set_xticks(angulos)
    ax.set_xticklabels(categorias, color=COR_TEXTO_SECUNDARIO, fontsize=9)
    ax.set_yticklabels([])
    ax.grid(color=COR_GRADE, linewidth=0.8)
    ax.spines["polar"].set_color(COR_GRADE)
    ax.tick_params(colors=COR_TEXTO_SECUNDARIO)

    fig.tight_layout(pad=1.2)

    buf = io.BytesIO()
    fig.savefig(buf, format="png", transparent=True)
    plt.close(fig)
    buf.seek(0)
    return buf.getvalue()


def montar_gauges(variaveis, dados_linha, dados_anteriores_linha):
    """Cria as figuras de gauge (valor + variação % vs. avaliação anterior)
    para uma lista de variáveis, a partir de uma linha de dados específica
    (permite reaproveitar para o atleta selecionado OU para qualquer outro
    atleta, no caso do relatório em lote). Retorna
    [(var, nome, fig, valor, min_v, max_v, valor_anterior), ...] — a figura
    Plotly é usada na tela; os dados crus (valor/min/max/valor_anterior) vêm
    junto pra o PDF poder desenhar o mesmo gauge com matplotlib, sem
    precisar do Kaleido. A lista segue sempre aos pares (direita, esquerda)
    do mesmo teste."""
    figuras = []

    for item in variaveis:
        if len(item) == 4:
            var, nome, min_v, max_v = item
        else:
            var, nome = item
            min_v, max_v = 0, 100

        valor = dados_linha.get(var)
        valor_anterior = dados_anteriores_linha.get(var) if dados_anteriores_linha is not None else None
        figuras.append((
            var,
            nome,
            gauge(valor, nome, min_v, max_v, valor_anterior, var=var),
            valor,
            min_v,
            max_v,
            valor_anterior,
        ))

    return figuras


def render_gauges(figuras):
    """Desenha os gauges em pares (direita/esquerda de um mesmo teste), um
    bloco por teste: nome completo do teste como título e, numa linha só,
    a imagem ilustrativa (quando cadastrada em ILUSTRACOES_TESTE) e os dois
    gauges, todos do mesmo tamanho — tudo dentro de UMA ÚNICA borda que
    abraça o bloco inteiro."""
    for i in range(0, len(figuras), 2):
        par = figuras[i:i + 2]
        var_base = _nome_base_teste(par[0][0])
        nome_teste = NOMES_TESTE.get(var_base, var_base.replace("_", " "))
        ilustracao = ILUSTRACOES_TESTE.get(var_base)
        tem_ilustracao = bool(ilustracao and os.path.exists(ilustracao))

        with st.container(border=True):
            st.markdown(f"**{nome_teste}**")

            if tem_ilustracao:
                # a coluna da imagem é mais estreita que as dos gauges, e a
                # imagem usa toda a largura do container da coluna (escala
                # junto com a tela, em vez de ficar travada num tamanho
                # fixo em pixels).
                col_img, col_d, col_e = st.columns([0.45, 1, 1])
                with col_img:
                    st.image(ilustracao, use_container_width=True)
                colunas_gauges = [col_d, col_e]
            else:
                colunas_gauges = st.columns(2)

            for col, (_, nome, fig, *_resto) in zip(colunas_gauges, par):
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


# -----------------------------------------------------------------------
# MAPA DE LESÕES: localização da região no corpo + seta indicando o local
# -----------------------------------------------------------------------
# Coordenadas calibradas visualmente sobre assets/corpo_frente.png (528x1063)
# e assets/corpo_costas.png (514x1042). Cada região tem 1 ou 2 pontos
# (esquerdo/direito) no formato (view, x_frac, y_frac), onde x_frac/y_frac
# são frações da largura/altura da imagem (0 a 1).
REGIOES_CORPO = {
    "cabeça":            [("frente", 0.50, 0.08)],
    "pescoço":           [("frente", 0.50, 0.17)],
    "ombro":             [("frente", 0.14, 0.22), ("frente", 0.86, 0.22)],
    "peito":             [("frente", 0.30, 0.285), ("frente", 0.70, 0.285)],
    "abdôme":            [("frente", 0.50, 0.40)],
    "abdome":            [("frente", 0.50, 0.40)],
    "braço":             [("frente", 0.10, 0.30), ("frente", 0.90, 0.30)],
    "cotovelo":          [("frente", 0.09, 0.37), ("frente", 0.91, 0.37)],
    "antebraço":         [("frente", 0.06, 0.43), ("frente", 0.94, 0.43)],
    "punho":             [("frente", 0.04, 0.485), ("frente", 0.96, 0.485)],
    "mão":               [("frente", 0.08, 0.55), ("frente", 0.92, 0.55)],
    "quadril":           [("frente", 0.30, 0.49), ("frente", 0.70, 0.49)],
    "virilha":           [("frente", 0.42, 0.53), ("frente", 0.58, 0.53)],
    "coxa anterior":     [("frente", 0.35, 0.62), ("frente", 0.65, 0.62)],
    "joelho":            [("frente", 0.38, 0.745), ("frente", 0.62, 0.745)],
    "perna":             [("frente", 0.38, 0.82), ("frente", 0.62, 0.82)],
    # "perna posterior" é a panturrilha (parte de trás da perna, vista de
    # costas) — um nome mais específico/comprido que "perna" sozinho, e
    # por isso tem prioridade sobre ele na hora de escolher a região (ver
    # localizar_no_corpo: a correspondência mais longa sempre vence).
    "perna posterior":   [("costas", 0.34, 0.80), ("costas", 0.66, 0.80)],
    "panturrilha":       [("costas", 0.34, 0.80), ("costas", 0.66, 0.80)],
    "tornozelo":         [("frente", 0.38, 0.92), ("frente", 0.62, 0.92)],
    "pé":                [("frente", 0.38, 0.97), ("frente", 0.62, 0.97)],
    "pe":                [("frente", 0.38, 0.97), ("frente", 0.62, 0.97)],

    # Regiões posteriores (vista de costas)
    "espinha torácica":  [("costas", 0.50, 0.25)],
    "espinha toracica":  [("costas", 0.50, 0.25)],
    "lombossacra":       [("costas", 0.50, 0.435)],
    "coxa posterior":    [("costas", 0.33, 0.63), ("costas", 0.67, 0.63)],
}

CORPO_X_RANGE = (-3, 3)
CORPO_Y_RANGE = (0, 10)

# a área visível do gráfico é um pouco mais larga/alta que a imagem do
# corpo em si (que continua ocupando só CORPO_X_RANGE/CORPO_Y_RANGE) —
# só o suficiente pra servir de "respiro" pros pontos de ancoragem das
# caixas. O espaço de verdade reservado pro TEXTO das caixas não sair
# cortado vem da margem fixa em pixels lá no fig.update_layout (ver
# comentário perto de lá) — não dá pra resolver isso só alargando esse
# range de dado, porque a largura da caixa é fixa em PIXELS, não em
# unidades de dado, então ela não escala junto com esse range.
EIXO_X_RANGE = (CORPO_X_RANGE[0] - 0.6, CORPO_X_RANGE[1] + 0.6)
EIXO_Y_RANGE = (CORPO_Y_RANGE[0] - 0.4, CORPO_Y_RANGE[1] + 0.5)


def _frac_para_dado(x_frac, y_frac):
    x = (x_frac - 0.5) * (CORPO_X_RANGE[1] - CORPO_X_RANGE[0])
    y = (1 - y_frac) * (CORPO_Y_RANGE[1] - CORPO_Y_RANGE[0])
    return x, y


# nomes de coluna aceitos (já normalizados: minúsculo, sem acento) para a
# região do corpo e para o lado da lesão, nessa ordem de preferência.
COLUNAS_REGIAO_ACEITAS = ("regiao_do_corpo", "regiao", "local", "local_da_lesao")
COLUNAS_LATERALIDADE_ACEITAS = ("lateralidade", "lado")


def _achar_coluna(colunas, nomes_aceitos):
    normalizadas = {_remover_acentos(c.lower()): c for c in colunas}
    for nome in nomes_aceitos:
        if nome in normalizadas:
            return normalizadas[nome]
    return None


def _limpar_texto_regiao(texto_regiao):
    """Remove um eventual código/prefixo tipo 'TP - ' ou 'F - ' que algumas
    linhas trazem antes do nome da região, só para exibição."""
    if not isinstance(texto_regiao, str):
        return ""
    return re.sub(r"^\s*[A-Za-zÀ-ÿ]{1,4}\s*-\s*", "", texto_regiao.strip())


def localizar_no_corpo(texto_regiao, lateralidade=None):
    """Procura, no texto da região da lesão (ex: 'TP - Coxa posterior'),
    qual região cadastrada em REGIOES_CORPO está mencionada, usando
    correspondência por palavra inteira (\\b) para não confundir, por
    exemplo, 'braço' com 'antebraço'.

    O lado (direita/esquerda) vem preferencialmente da coluna própria de
    lateralidade; se ela não vier preenchida, tenta extrair do próprio
    texto da região como alternativa. Retorna uma lista de pontos
    [(view, x_frac, y_frac), ...] — 1 ponto se o lado for identificado,
    ou os 2 (ambos os lados) se não for."""
    if not isinstance(texto_regiao, str) or not texto_regiao.strip():
        return []

    texto = _remover_acentos(texto_regiao.strip().lower())

    melhor_regiao = None
    melhor_tamanho = -1
    for nome_regiao in REGIOES_CORPO:
        nome_normalizado = _remover_acentos(nome_regiao)
        if re.search(r"\b" + re.escape(nome_normalizado) + r"\b", texto):
            if len(nome_normalizado) > melhor_tamanho:
                melhor_regiao = nome_regiao
                melhor_tamanho = len(nome_normalizado)

    if melhor_regiao is None:
        return []

    pontos = REGIOES_CORPO[melhor_regiao]

    if len(pontos) == 1:
        return pontos

    texto_lado = _remover_acentos(str(lateralidade)).strip().lower() if isinstance(lateralidade, str) and lateralidade.strip() else texto

    lado_direito = bool(re.search(r"\bdireit[ao]\b", texto_lado))
    lado_esquerdo = bool(re.search(r"\besquerd[ao]\b", texto_lado))

    if lado_direito and not lado_esquerdo:
        # por convenção de calibração, o primeiro ponto é o lado esquerdo
        # da imagem (direita anatômica do atleta, de frente para nós)
        return [pontos[0]]
    if lado_esquerdo and not lado_direito:
        return [pontos[1]]

    return pontos


def _extrair_data_lesao(lesao):
    """Lê a data da lesão (coluna 'Data_da_lesão'/'Data_da_lesao') e tenta
    interpretá-la como data de verdade, pra poder ORDENAR as lesões do
    mais antigo pro mais novo dentro de uma mesma caixa. Retorna um
    pd.Timestamp, ou pd.NaT se a data estiver vazia/não reconhecida."""
    for nome_coluna in ("Data_da_lesão", "Data_da_lesao"):
        if nome_coluna in lesao and pd.notna(lesao.get(nome_coluna)):
            valor = str(lesao[nome_coluna]).strip()
            if valor and valor != "None":
                return pd.to_datetime(valor, dayfirst=True, errors="coerce")
    return pd.NaT


def _texto_caixa_lesao(lesao, coluna_regiao, coluna_lateralidade):
    """Monta o texto (em HTML simples, aceito pelas anotações do Plotly)
    de UMA lesão, no formato: 'Diagnóstico — Região (Lado, Tipo)' seguido
    de 'Data · Afastamento'."""

    def valor(nome_coluna):
        v = lesao.get(nome_coluna) if nome_coluna else None
        return str(v).strip() if pd.notna(v) and str(v).strip() not in ("", "None") else ""

    diagnostico = valor("Diagnostico") or valor("Diagnóstico") or "Lesão"
    regiao = _limpar_texto_regiao(valor(coluna_regiao))
    lado = valor(coluna_lateralidade)
    tipo = valor("Tipo_da_lesão") or valor("Tipo_da_lesao")
    data = valor("Data_da_lesão") or valor("Data_da_lesao")
    afastamento = valor("Tempo_de_afastamento")

    complemento = ", ".join(p for p in (lado, tipo) if p)
    titulo_plano = diagnostico
    if regiao:
        titulo_plano += f" — {regiao}"
    if complemento:
        titulo_plano += f" ({complemento})"

    # quebra o título em várias linhas curtas, pra caixa não ficar larga
    # demais e sair da área visível do gráfico.
    titulo_quebrado = "<br>".join(textwrap.wrap(titulo_plano, width=26)) or titulo_plano
    linha_titulo = f"<b>{titulo_quebrado}</b>"

    # Data e afastamento ficam em linhas separadas (em vez de uma só,
    # unidas por " · ") — uma linha comprida sozinha alargaria a caixa
    # toda, mesmo com o título quebrado em linhas curtas.
    partes_info = [p for p in (
        f"Data: {data}" if data else "",
        f"Afastamento: {afastamento} dias" if afastamento else "",
    ) if p]
    linha_info = "<br>".join(partes_info)

    return linha_titulo + (f"<br><span style='font-size:11px'>{linha_info}</span>" if linha_info else "")


def montar_figura_corpo(lesoes_df, view):
    """Monta a figura do boneco (frente ou costas) com uma seta + caixa de
    texto para cada REGIÃO lesionada nessa vista — se o atleta tiver mais
    de uma lesão na mesma região, todas aparecem juntas, empilhadas dentro
    de uma única caixa."""
    caminho_imagem = CORPO_FRENTE_PATH if view == "frente" else CORPO_COSTAS_PATH

    fig = go.Figure()

    fig.update_xaxes(range=list(EIXO_X_RANGE), visible=False, fixedrange=True)
    # o range do eixo Y é calculado mais abaixo, depois de empilhar as
    # caixas de lesão — ele precisa se adaptar ao que elas realmente
    # ocupam, em vez de usar um intervalo fixo (ver comentário lá).

    if os.path.exists(caminho_imagem):
        fig.add_layout_image(dict(
            source=Image.open(caminho_imagem),
            xref="x", yref="y",
            x=CORPO_X_RANGE[0], y=CORPO_Y_RANGE[1],
            sizex=CORPO_X_RANGE[1] - CORPO_X_RANGE[0],
            sizey=CORPO_Y_RANGE[1] - CORPO_Y_RANGE[0],
            sizing="stretch",
            layer="below",
        ))

    coluna_regiao = _achar_coluna(lesoes_df.columns, COLUNAS_REGIAO_ACEITAS)
    coluna_lateralidade = _achar_coluna(lesoes_df.columns, COLUNAS_LATERALIDADE_ACEITAS)

    # agrupa as lesões por ponto exato no boneco (view, x_frac, y_frac) —
    # assim, duas lesões na mesma região viram UMA caixa só, com as duas
    # listadas dentro.
    grupos = {}

    for _, lesao in lesoes_df.iterrows():
        texto_regiao = lesao.get(coluna_regiao) if coluna_regiao else None
        lateralidade = lesao.get(coluna_lateralidade) if coluna_lateralidade else None
        pontos = [p for p in localizar_no_corpo(texto_regiao, lateralidade) if p[0] == view]

        if not pontos:
            continue

        texto_lesao = _texto_caixa_lesao(lesao, coluna_regiao, coluna_lateralidade)
        data_lesao = _extrair_data_lesao(lesao)

        for ponto in pontos:
            grupos.setdefault(ponto, []).append((data_lesao, texto_lesao))

    # monta a lista de itens (ponto + texto já combinado) e divide em duas
    # colunas (esquerda/direita do canvas) pra empilhar as caixas de cima
    # pra baixo sem sobrepor — cada caixa fica numa coluna fixa fora do
    # corpo, com uma linha fina ligando até o ponto exato da lesão.
    itens = []
    for (_, x_frac, y_frac), entradas in grupos.items():
        # dentro de uma mesma caixa (quando há mais de uma lesão na mesma
        # região), a mais ANTIGA aparece primeiro — faz mais sentido ler o
        # histórico dessa região em ordem cronológica. Lesões sem data
        # reconhecida ficam por último, nessa ordem.
        entradas_ordenadas = sorted(
            entradas,
            key=lambda e: (e[0] is None or pd.isna(e[0]), e[0] if e[0] is not None and pd.notna(e[0]) else pd.Timestamp.max),
        )
        textos = [texto for _, texto in entradas_ordenadas]
        x_ponta, y_ponta = _frac_para_dado(x_frac, y_frac)
        texto_caixa = "<br>—<br>".join(textos)
        n_linhas = texto_caixa.count("<br>") + 1
        altura_estimada = 0.60 * n_linhas + 0.55
        itens.append(dict(x_ponta=x_ponta, y_ponta=y_ponta, texto=texto_caixa, altura=altura_estimada))

    # As caixas ficam empilhadas em duas colunas fixas, uma de cada lado
    # do corpo, de cima pra baixo — tudo em coordenada de DADO (testamos
    # usar coordenada "domain"/fração da figura pra blindar contra telas
    # estreitas, mas essa combinação específica do Plotly não respeita a
    # posição pedida e empilha tudo no mesmo lugar; por isso a margem
    # EIXO_X_RANGE existe — ela reserva espaço de sobra nas laterais só
    # pra essas caixas, fora da área ocupada pela imagem do corpo).
    # px_por_unidade é a mesma constante usada lá embaixo pra definir a
    # altura final da figura — mantê-las iguais é o que garante que estas
    # alturas (calculadas aqui em unidades de dado, a partir da contagem
    # de linhas) batam com o tamanho real que o Plotly vai renderizar.
    px_por_unidade = 45
    x_coluna = CORPO_X_RANGE[1] + 0.3
    gap = 26 / px_por_unidade  # ~26px de respiro entre uma caixa e outra
    altura_linha = 19 / px_por_unidade  # ~19px por linha de texto
    extra_altura = 24 / px_por_unidade  # padding interno da caixa (borderpad*2 + folga)

    coluna_esquerda = sorted([i for i in itens if i["x_ponta"] <= 0], key=lambda i: -i["y_ponta"])
    coluna_direita = sorted([i for i in itens if i["x_ponta"] > 0], key=lambda i: -i["y_ponta"])

    def _empilhar(coluna, x_origem, xanchor):
        # cada caixa tenta nascer na MESMA altura do seu próprio ponto (só
        # um pouco acima dele) — isso mantém a linha curta e evita que ela
        # cruze com a linha de uma lesão do outro lado do corpo. Só quando
        # isso bateria na caixa anterior (de cima pra baixo, na mesma
        # coluna) é que a caixa é empurrada pra baixo, o mínimo necessário.
        # IMPORTANTE: não existe mais um "piso" fixo pra essa conta — um
        # clamp fixo era exatamente o que forçava duas caixas grandes a se
        # sobreporem quando a coluna tinha lesões demais (ou texto longo)
        # pra caber no espaço de antes. Agora o range vertical do gráfico
        # inteiro se ajusta DEPOIS, pra sempre caber tudo que foi calculado
        # aqui, então a pilha pode crescer livremente pra baixo.
        teto_disponivel = None
        for item in coluna:
            n_linhas_total = item["texto"].count("<br>") + 1
            altura = altura_linha * n_linhas_total + extra_altura

            y_desejado = item["y_ponta"] + 0.9
            if teto_disponivel is not None:
                y_desejado = min(y_desejado, teto_disponivel - gap - altura / 2)

            item["x_origem"] = x_origem
            item["y_origem"] = y_desejado
            item["altura"] = altura
            item["xanchor"] = xanchor
            teto_disponivel = item["y_origem"] - altura / 2

    _empilhar(coluna_esquerda, -x_coluna, "right")
    _empilhar(coluna_direita, x_coluna, "left")

    # O range vertical do eixo não é mais fixo: ele se ajusta ao que as
    # pilhas de caixas acima realmente precisam, pra nunca cortar nem
    # forçar sobreposição. A altura final da figura (abaixo) cresce junto,
    # mantendo pixels-por-unidade-de-dado CONSTANTE — é isso que garante
    # que a estimativa de altura de caixa (em unidades de dado) sempre
    # corresponda ao tamanho real renderizado, não importa quantas lesões
    # tenham entrado nessa pilha.
    todos_itens = coluna_esquerda + coluna_direita
    if todos_itens:
        topo = max([CORPO_Y_RANGE[1]] + [i["y_origem"] + i["altura"] / 2 for i in todos_itens])
        base = min([CORPO_Y_RANGE[0]] + [i["y_origem"] - i["altura"] / 2 for i in todos_itens])
    else:
        topo, base = CORPO_Y_RANGE[1], CORPO_Y_RANGE[0]
    eixo_y_range = (base - 0.4, topo + 0.5)

    fig.update_yaxes(range=list(eixo_y_range), visible=False, fixedrange=True, scaleanchor="x")

    anotacoes = []
    pontas_x, pontas_y = [], []

    for item in coluna_esquerda + coluna_direita:
        anotacoes.append(dict(
            x=item["x_ponta"], y=item["y_ponta"], ax=item["x_origem"], ay=item["y_origem"],
            xref="x", yref="y", axref="x", ayref="y",
            showarrow=True, arrowhead=0, arrowwidth=1.6, arrowcolor=COR_PRIMARIA,
            text=item["texto"], align="left",
            font=dict(size=12, color=COR_TEXTO),
            # fundo da caixa acompanha o tema (claro/escuro) — hardcoded
            # branco faria o texto claro do modo escuro ficar ilegível.
            bgcolor=_hex_para_rgba(COR_SUPERFICIE, 0.96), bordercolor=COR_PRIMARIA, borderwidth=1.3,
            borderpad=6,
            xanchor=item["xanchor"],
        ))

        pontas_x.append(item["x_ponta"])
        pontas_y.append(item["y_ponta"])

    if pontas_x:
        fig.add_trace(go.Scatter(
            x=pontas_x, y=pontas_y, mode="markers",
            marker=dict(size=12, color=COR_PRIMARIA, line=dict(color="white", width=1)),
            hoverinfo="skip",
        ))

    margem = dict(l=180, r=180, t=60, b=130)

    # A altura da figura (em pixels) acompanha o range vertical calculado
    # acima, SEMPRE na mesma proporção pixels-por-unidade-de-dado — isso é
    # o que garante que a estimativa de altura de cada caixa (feita em
    # unidades de dado, lá em cima) corresponda ao tamanho real renderizado
    # em pixels, não importa se a pilha de lesões ficou pequena ou grande.
    # Antes a altura era um valor fixo (620px): com uma pilha de caixas
    # maior que o espaço vertical fixo previa, a única saída era ou cortar
    # a caixa na borda, ou empurrá-la pra cima de volta por cima da caixa
    # anterior — foi exatamente essa a causa das caixas "esbarrando".
    # (px_por_unidade é definida mais acima, antes de empilhar as caixas.)
    altura_fig = (eixo_y_range[1] - eixo_y_range[0]) * px_por_unidade + margem["t"] + margem["b"]
    altura_fig = max(500, min(altura_fig, 1400))

    fig.update_layout(
        images=fig.layout.images,
        annotations=anotacoes,
        height=altura_fig,
        # Margens generosas e FIXAS (em pixels): as caixas de lesão são
        # ancoradas em coordenadas de dado perto da borda do eixo, mas o
        # texto delas se estende para fora dali por uma largura em PIXELS
        # (não em unidades de dado). Com margem zero/pequena, essa parte
        # da caixa cai fora da área do papel e é cortada pela borda da
        # imagem — essa foi a causa real das caixas "esbarrando"/linhas
        # "sumindo" perto das bordas. Reservar essa margem fixa resolve,
        # porque ela não depende da largura total renderizada (ao
        # contrário de só alargar o range de dado, que escala com ela).
        margin=margem,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        showlegend=False,
    )
    return fig


def contar_lesoes_nao_localizadas(lesoes_df):
    """Conta quantas lesões não puderam ser associadas a nenhuma região
    conhecida (independente de vista frente/costas) — usado só para
    avisar o usuário, sem reexibir os dados brutos em tabela."""
    coluna_regiao = _achar_coluna(lesoes_df.columns, COLUNAS_REGIAO_ACEITAS)
    coluna_lateralidade = _achar_coluna(lesoes_df.columns, COLUNAS_LATERALIDADE_ACEITAS)

    if coluna_regiao is None:
        return len(lesoes_df)

    total = 0
    for _, lesao in lesoes_df.iterrows():
        texto_regiao = lesao.get(coluna_regiao)
        lateralidade = lesao.get(coluna_lateralidade) if coluna_lateralidade else None
        if not localizar_no_corpo(texto_regiao, lateralidade):
            total += 1
    return total


# -----------------------
# RELATÓRIO EM PDF (usa as mesmas figuras mostradas na tela)
# -----------------------
ALTURA_PAGINA_UTIL = 282  # a4, margem inferior de ~15mm já considerada


def _garantir_espaco(pdf, altura_necessaria, margem_topo=15):
    """Quebra de página estratégica: só avança de página se o bloco
    inteiro que vem a seguir (ex: um gauge, uma tabela, o radar) não
    couber no que resta da página atual — assim nenhum gráfico ou tabela
    fica cortado ao meio entre duas páginas."""
    if pdf.get_y() + altura_necessaria > ALTURA_PAGINA_UTIL:
        pdf.add_page()
        pdf.set_y(margem_topo)


def _adicionar_grade_imagens(pdf, figuras, largura_px=560, altura_px=340, escala=1.0):
    """Desenha os gauges em pares (direita/esquerda de um mesmo teste), um
    bloco por teste — igual à tela: nome completo do teste como título e,
    numa linha só, a imagem ilustrativa (quando cadastrada em
    ILUSTRACOES_TESTE) e os dois gauges, todos do mesmo tamanho — com UMA
    ÚNICA borda abraçando o bloco inteiro (título + linha de imagens)."""
    margem = 12
    gap = 5
    padding_interno = 3
    largura_util = 210 - 2 * margem
    cor_borda = (225, 224, 217)  # sempre neutra/clara, independente do tema

    for i in range(0, len(figuras), 2):
        par = figuras[i:i + 2]
        var_base = _nome_base_teste(par[0][0])
        nome_teste = NOMES_TESTE.get(var_base, var_base.replace("_", " "))
        ilustracao = ILUSTRACOES_TESTE.get(var_base)
        tem_ilustracao = bool(ilustracao and os.path.exists(ilustracao))

        largura_util_interna = largura_util - 2 * padding_interno

        # a imagem usa só uma FRAÇÃO da largura de um gauge — bem menor,
        # só como referência visual do teste, não do mesmo tamanho.
        fracao_imagem = 0.85

        if tem_ilustracao:
            largura_gauge = (largura_util_interna - gap * 2) / (2 + fracao_imagem)
            largura_imagem = largura_gauge * fracao_imagem
        else:
            largura_gauge = (largura_util_interna - gap) / 2
            largura_imagem = 0

        altura_gauge = largura_gauge * (altura_px / largura_px)

        altura_ilustracao = 0
        if tem_ilustracao:
            with Image.open(ilustracao) as img_ref:
                altura_ilustracao = largura_imagem * (img_ref.height / img_ref.width)

        altura_linha_itens = max(altura_gauge, altura_ilustracao)
        altura_titulo = 7
        altura_total = padding_interno + altura_titulo + altura_linha_itens + padding_interno

        _garantir_espaco(pdf, altura_total)
        y = pdf.get_y()

        # título do teste
        pdf.set_xy(margem + padding_interno, y + padding_interno)
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(20, 20, 20)
        pdf.cell(largura_util_interna, altura_titulo, nome_teste)
        pdf.set_text_color(0, 0, 0)

        # imagem (pequena) + os dois gauges, lado a lado, centralizados
        # verticalmente dentro da altura da linha
        x = margem + padding_interno
        y_itens = y + padding_interno + altura_titulo

        if tem_ilustracao:
            y_centralizada = y_itens + (altura_linha_itens - altura_ilustracao) / 2
            pdf.image(ilustracao, x=x, y=y_centralizada, w=largura_imagem)
            x += largura_imagem + gap

        for var, nome, _fig, valor, min_v, max_v, valor_anterior in par:
            png = _gauge_png(valor, nome, min_v, max_v, valor_anterior, var,
                              largura_px=largura_px, altura_px=altura_px)
            y_centralizada = y_itens + (altura_linha_itens - altura_gauge) / 2
            pdf.image(io.BytesIO(png), x=x, y=y_centralizada, w=largura_gauge)
            x += largura_gauge + gap

        # uma única borda abraçando o bloco inteiro (título + imagens)
        pdf.set_draw_color(*cor_borda)
        pdf.rect(margem, y, largura_util, altura_total)

        pdf.set_y(y + altura_total + 4)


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
    pdf.set_auto_page_break(auto=False)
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

    def titulo_secao(texto, altura_bloco_seguinte=0):
        # evita um título "órfão" sozinho no fim da página, sem nada do
        # conteúdo da seção logo abaixo.
        _garantir_espaco(pdf, 12 + altura_bloco_seguinte)
        pdf.set_font("Helvetica", "B", 13)
        pdf.set_text_color(*COR_PRIMARIA_RGB)
        pdf.cell(0, 9, texto, ln=True)
        pdf.set_text_color(0, 0, 0)

    titulo_secao("Mobilidade", altura_bloco_seguinte=40)
    _adicionar_grade_imagens(pdf, figuras_mob)

    titulo_secao("Flexibilidade", altura_bloco_seguinte=40)
    _adicionar_grade_imagens(pdf, figuras_flex)

    largura_mm_radar = 110
    altura_mm_radar = largura_mm_radar * (420 / 520)
    titulo_secao("Z-score", altura_bloco_seguinte=altura_mm_radar)
    png_radar = _radar_png(dados, largura_px=520, altura_px=420)
    pdf.image(io.BytesIO(png_radar), x=(210 - largura_mm_radar) / 2, w=largura_mm_radar)
    pdf.set_y(pdf.get_y() + altura_mm_radar + 6)

    titulo_secao("SHT", altura_bloco_seguinte=28)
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

    _adicionar_corpo_lesoes_pdf(pdf, lesoes_df, titulo_secao)

    return bytes(pdf.output())


def _adicionar_corpo_lesoes_pdf(pdf, lesoes_df, titulo_secao):
    """Desenha, numa página em paisagem, os dois bonecos (vista frontal e
    posterior) com as setas/caixas apontando pra cada região lesionada —
    o mesmo mapa de lesões que aparece no site, no lugar da antiga tabela
    crua."""

    if lesoes_df.empty:
        pdf.add_page(orientation="L")
        pdf.set_xy(12, 15)
        titulo_secao("Lesoes")
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, "Nenhuma lesao registrada para esse atleta.", ln=True)
        return

    pdf.add_page(orientation="L")
    pdf.set_xy(12, 15)
    titulo_secao("Lesoes")

    fig_frente = montar_figura_corpo(lesoes_df, "frente")
    fig_costas = montar_figura_corpo(lesoes_df, "costas")

    largura_png, altura_png = 900, 1000
    margem = 10
    largura_disponivel = pdf.w - 2 * margem
    largura_mm = (largura_disponivel - 8) / 2
    altura_mm = largura_mm * (altura_png / largura_png)

    y = pdf.get_y() + 2
    png_frente = fig_frente.to_image(format="png", width=largura_png, height=altura_png, scale=1.0)
    png_costas = fig_costas.to_image(format="png", width=largura_png, height=altura_png, scale=1.0)

    pdf.image(io.BytesIO(png_frente), x=margem, y=y, w=largura_mm)
    pdf.image(io.BytesIO(png_costas), x=margem + largura_mm + 8, y=y, w=largura_mm)
    pdf.set_y(y + altura_mm + 4)

    nao_localizadas = contar_lesoes_nao_localizadas(lesoes_df)
    if nao_localizadas:
        pdf.set_font("Helvetica", "I", 9)
        pdf.set_text_color(82, 81, 78)  # cinza secundário (COR_TEXTO_SECUNDARIO)
        pdf.cell(0, 6, f"{nao_localizadas} lesao(oes) nao puderam ser localizadas automaticamente no corpo.", ln=True)
        pdf.set_text_color(0, 0, 0)


def preparar_dados_relatorio(df_avaliacao_atleta, ano, av):
    """Monta tudo o que gerar_pdf() precisa para UM atleta/ano/avaliação:
    a linha de dados, a anterior, os gauges e o radar. Fica isolado numa
    função própria para poder ser chamado tanto no relatório individual
    quanto no relatório em lote (todos os atletas de uma vez)."""
    dados_filtrados = df_avaliacao_atleta[
        (df_avaliacao_atleta["Ano"] == ano) & (df_avaliacao_atleta["Av"] == av)
    ]
    if dados_filtrados.empty:
        return None

    linha = dados_filtrados.iloc[0]
    linha_anterior = obter_avaliacao_anterior(df_avaliacao_atleta, ano, av)

    figuras_mob = montar_gauges(variaveis_mob, linha, linha_anterior)
    figuras_flex = montar_gauges(variaveis_flex, linha, linha_anterior)

    fig_radar = construir_fig_radar(linha)

    return linha, linha_anterior, figuras_mob, figuras_flex, fig_radar


def construir_fig_radar(linha_dados):
    fig_radar = go.Figure()

    fig_radar.add_trace(go.Scatterpolar(
        r=[
            safe(linha_dados.get("z_flex_q")),
            safe(linha_dados.get("Z_iqt")),
            safe(linha_dados.get("Z_rot_ex")),
            safe(linha_dados.get("Z_rot_in")),
            safe(linha_dados.get("Z_ilp")),
            safe(linha_dados.get("Z_reto_femo")),
            safe(linha_dados.get("Z_dorsi")),
            safe(linha_dados.get("Z_adu"))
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
    return fig_radar


def lesoes_do_atleta(nome_atleta):
    lesoes = df_lesoes[df_lesoes["Nome"] == nome_atleta]

    colunas_remover = [
        "Idade", "Posição", "Exame_de_imagem",
        "Data_da_cirurgia", "Tempo_de_lesão",
        "Prognostico", "Status",
        "Modo_de_inicio", "Modo_de_início",
    ]

    lesoes = lesoes.drop(columns=[c for c in colunas_remover if c in lesoes.columns], errors="ignore")
    lesoes = lesoes.iloc[:, 1:] if lesoes.shape[1] > 1 else lesoes
    return lesoes


# Quantos atletas processar por vez no relatório em lote. O motivo original
# de processar aos poucos era o Kaleido/Chromium (usado pra "tirar print"
# de cada gráfico e colocar no PDF): cada atleta chegou a gerar ~19 imagens
# assim, e essa memória ia se acumulando e nunca era devolvida sozinha.
#
# A gente já tentou várias coisas pra isso (reiniciar o Kaleido entre
# grupos, isolar cada atleta num processo separado) e todas falharam de
# jeitos diferentes no Render. A correção de verdade foi trocar o MOTOR dos
# gauges e do gráfico de Z-score: agora eles são desenhados com matplotlib
# (_gauge_png/_radar_png), que não abre navegador nenhum e libera a memória
# de verdade a cada imagem (plt.close). Isso tirou 17 das ~19 imagens por
# atleta do Kaleido — só os 2 mapas de lesão (corpo frente/costas) ainda
# usam Kaleido, bem mais leve. Um teste local gerando 20 PDFs em sequência
# no mesmo processo mostrou memória praticamente ESTÁVEL (sem crescer a
# cada atleta), bem diferente do padrão de antes.
#
# Mesmo assim, mantemos o processamento em grupos pequenos como segunda
# camada de segurança, já que o Render é bem mais apertado de memória do
# que este ambiente de teste.
TAMANHO_LOTE_RELATORIO_GERAL = 4


def gerar_pdfs_lote_atletas(ano, av, nomes_atletas):
    """Gera o PDF de um GRUPO PEQUENO de atletas (não todos de uma vez) e
    devolve um dict {nome_do_arquivo: bytes_do_pdf}, além da lista de
    quem não deu pra gerar (erro inesperado nesse atleta específico —
    não derruba o lote inteiro)."""
    resultados = {}
    falharam = []

    for nome_atleta in nomes_atletas:
        try:
            df_atleta = df_avaliacao[df_avaliacao["Nome"] == nome_atleta]
            resultado = preparar_dados_relatorio(df_atleta, ano, av)
            if resultado is None:
                continue

            linha, linha_anterior, figuras_mob_a, figuras_flex_a, fig_radar_a = resultado
            lesoes_a = lesoes_do_atleta(nome_atleta)

            pdf_bytes = gerar_pdf(
                nome_atleta, ano, av, linha, linha_anterior,
                figuras_mob_a, figuras_flex_a, fig_radar_a, lesoes_a,
            )
            nome_arquivo = f"{str(nome_atleta).replace(' ', '_')}_{ano}_{av}.pdf"
            resultados[nome_arquivo] = pdf_bytes

            del figuras_mob_a, figuras_flex_a, fig_radar_a, pdf_bytes, linha, linha_anterior
        except Exception:
            falharam.append(str(nome_atleta))

    gc.collect()
    return resultados, falharam


# Os 8 testes mostrados no relatório geral (mesma ordem Mobilidade ->
# Flexibilidade dos gauges), cada um com um nome curto pra caber na grade.
TESTES_RELATORIO_GERAL = [
    "Rot_externa", "Rot_interna", "Dorsiflexão", "Flexão_quadril",
    "Adutores", "Reto_femoral", "IQT", "Iliopsoas",
]

NOMES_TESTE_CURTO = {
    "Rot_externa": "Rotação externa",
    "Rot_interna": "Rotação interna",
    "Dorsiflexão": "Dorsiflexão",
    "Flexão_quadril": "Flexão quadril",
    "Adutores": "Adutores",
    "Reto_femoral": "Reto femoral",
    "IQT": "IQT",
    "Iliopsoas": "Iliopsoas",
}


def gerar_relatorio_geral_pdf(ano, av):
    """Gera um PDF-resumo de TODOS os atletas que têm dados na MESMA
    Ano/Avaliação selecionada no momento no app (ex.: Ano 'dezembro-26' /
    Av 'Av 1') — uma linha (bloco) por atleta: nome + foto à esquerda, e
    os 8 testes (Direita/Esquerda) organizados numa grade à direita.
    Cabeçalho com o nome do app só no início da folha."""
    df_filtrado = df_avaliacao[
        (df_avaliacao["Ano"] == ano) & (df_avaliacao["Av"] == av)
    ]

    pdf = FPDF()
    pdf.set_auto_page_break(auto=False)
    pdf.add_page()

    # Cabeçalho (mesmo estilo do relatório individual), só no início da folha
    pdf.set_fill_color(*COR_PRIMARIA_RGB)
    pdf.rect(0, 0, 210, 28, style="F")

    if os.path.exists(LOGO_PATH):
        pdf.image(LOGO_PATH, x=8, y=3, h=22)
        texto_x = 34
    else:
        texto_x = 10

    pdf.set_xy(texto_x, 6)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(0, 7, "Relatorio Geral - Todos os Atletas", ln=True)
    pdf.set_x(texto_x)
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 5, f"Ano {ano}  |  Avaliacao {av}", ln=True)
    pdf.set_x(texto_x)
    pdf.set_font("Helvetica", "", 8)
    pdf.cell(0, 4, f"Relatorio gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')}", ln=True)
    pdf.set_text_color(0, 0, 0)
    pdf.set_y(34)

    margem = 12
    gap = 5
    largura_util = 210 - 2 * margem
    largura_esquerda = 38
    largura_direita = largura_util - largura_esquerda - gap

    altura_nome = 8
    altura_foto = 28
    altura_bloco = altura_nome + altura_foto  # mesma altura total da caixa da direita

    n_cols_grade = 4
    n_linhas_grade = 2
    largura_celula = largura_direita / n_cols_grade
    altura_celula = altura_bloco / n_linhas_grade

    cor_borda = (225, 224, 217)  # sempre neutra/clara
    cor_ok_rgb = _hex_para_rgb(COR_OK)
    cor_fora_rgb = _hex_para_rgb(COR_FORA)
    cor_neutra_rgb = (90, 90, 90)

    nomes_atletas = sorted(df_filtrado["Nome"].dropna().unique())

    for nome_atleta in nomes_atletas:
        linha = df_filtrado[df_filtrado["Nome"] == nome_atleta].iloc[0]

        _garantir_espaco(pdf, altura_bloco + 6)
        y = pdf.get_y()
        x = margem

        # --- caixa do nome (topo, à esquerda) ---
        pdf.set_draw_color(*cor_borda)
        pdf.rect(x, y, largura_esquerda, altura_nome)
        pdf.set_xy(x + 2, y + 1.8)
        pdf.set_font("Helvetica", "B", 9)
        pdf.multi_cell(largura_esquerda - 4, 4, str(nome_atleta), align="L")

        # --- caixa da foto (embaixo, à esquerda) ---
        y_foto = y + altura_nome
        pdf.rect(x, y_foto, largura_esquerda, altura_foto)
        url_foto = obter_url_foto(nome_atleta)
        foto_bytes = _baixar_imagem_bytes(url_foto) if url_foto else None
        if foto_bytes:
            try:
                img_pil = Image.open(io.BytesIO(foto_bytes))
                razao = img_pil.width / img_pil.height
                h_img = altura_foto - 4
                w_img = h_img * razao
                if w_img > largura_esquerda - 4:
                    w_img = largura_esquerda - 4
                    h_img = w_img / razao
                pdf.image(
                    io.BytesIO(foto_bytes),
                    x=x + (largura_esquerda - w_img) / 2,
                    y=y_foto + (altura_foto - h_img) / 2,
                    w=w_img, h=h_img,
                )
            except Exception:
                pass

        # --- caixa dos testes (à direita, grade 4x2) ---
        x_direita = x + largura_esquerda + gap
        pdf.set_draw_color(*cor_borda)
        pdf.rect(x_direita, y, largura_direita, altura_bloco)

        for i, var_base in enumerate(TESTES_RELATORIO_GERAL):
            col = i % n_cols_grade
            lin = i // n_cols_grade
            cx = x_direita + col * largura_celula
            cy = y + lin * altura_celula

            nome_curto = NOMES_TESTE_CURTO.get(var_base, var_base)
            valor_d = linha.get(f"{var_base}_direita")
            valor_e = linha.get(f"{var_base}_esquerda")

            pdf.set_xy(cx + 2, cy + 2)
            pdf.set_font("Helvetica", "B", 7.5)
            pdf.set_text_color(60, 60, 60)
            pdf.multi_cell(largura_celula - 4, 3.4, nome_curto, align="L")

            y_valores = cy + altura_celula - 9
            pdf.set_font("Helvetica", "", 8.5)

            if valor_d is not None and pd.notna(valor_d):
                ok_d = dentro_do_parametro(f"{var_base}_direita", valor_d)
                cor_d = cor_fora_rgb if ok_d is False else (cor_ok_rgb if ok_d else cor_neutra_rgb)
                texto_d = f"D: {_formatar_numero(valor_d)}"
            else:
                cor_d = cor_neutra_rgb
                texto_d = "D: -"
            pdf.set_xy(cx + 2, y_valores)
            pdf.set_text_color(*cor_d)
            pdf.cell(largura_celula - 4, 4, texto_d)

            if valor_e is not None and pd.notna(valor_e):
                ok_e = dentro_do_parametro(f"{var_base}_esquerda", valor_e)
                cor_e = cor_fora_rgb if ok_e is False else (cor_ok_rgb if ok_e else cor_neutra_rgb)
                texto_e = f"E: {_formatar_numero(valor_e)}"
            else:
                cor_e = cor_neutra_rgb
                texto_e = "E: -"
            pdf.set_xy(cx + 2, y_valores + 4.2)
            pdf.set_text_color(*cor_e)
            pdf.cell(largura_celula - 4, 4, texto_e)

        pdf.set_text_color(0, 0, 0)
        pdf.set_y(y + altura_bloco + 6)

    return bytes(pdf.output())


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
                    sorted(df_avaliacao["Nome"].dropna().unique()),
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
    ("Rot_externa_direita", "Direita"),
    ("Rot_externa_esquerda", "Esquerda"),
    ("Rot_interna_direita", "Direita"),
    ("Rot_interna_esquerda", "Esquerda"),
    ("Dorsiflexão_direita", "Direita", 10, 50),
    ("Dorsiflexão_esquerda", "Esquerda", 10, 50),
]

variaveis_flex = [
    ("Flexão_quadril_direita", "Direita", 0, 160),
    ("Flexão_quadril_esquerda", "Esquerda", 0, 160),
    ("Adutores_direita", "Direita", 0, 30),
    ("Adutores_esquerda", "Esquerda", 0, 30),

    ("Reto_femoral_direita", "Direita", 50, 120),
    ("Reto_femoral_esquerda", "Esquerda", 50, 120),
    ("IQT_direita", "Direita", 90, 180),
    ("IQT_esquerda", "Esquerda", 90, 180),

    ("Iliopsoas_direita", "Direita", -20, 20),
    ("Iliopsoas_esquerda", "Esquerda", -20, 20),
]

# figuras dos gauges — geradas uma única vez e reaproveitadas na tela e no PDF
figuras_mob = montar_gauges(variaveis_mob, dados, dados_anteriores)
figuras_flex = montar_gauges(variaveis_flex, dados, dados_anteriores)

# tabela de lesões filtrada (usada na tela, no mapa de lesões e no PDF)
lesoes = lesoes_do_atleta(atleta)

# -----------------------
# Z-SCORE (figura criada aqui para poder ser reaproveitada no PDF)
# -----------------------
fig_radar = construir_fig_radar(dados)

# PDF individual só é gerado sob demanda (evita reexportar ~20 imagens a
# cada troca de filtro)
chave_relatorio_atual = f"{atleta}|{ano}|{av}"

if "pdf_bytes" not in st.session_state:
    st.session_state.pdf_bytes = None
    st.session_state.pdf_chave = None

if "lote_chave" not in st.session_state:
    st.session_state.lote_chave = None
    st.session_state.lote_pendentes = None    # None = nenhum lote em andamento
    st.session_state.lote_feitos = {}         # {nome_arquivo: pdf_bytes}
    st.session_state.lote_falharam = []
    st.session_state.lote_zip_pronto = None
    st.session_state.lote_qtd_gerados = 0

if "geral_bytes" not in st.session_state:
    st.session_state.geral_bytes = None
    st.session_state.geral_chave = None

col_btn_individual, col_btn_lote, col_btn_geral = st.columns(3)

with col_btn_individual:
    if st.button("📄 Gerar relatório em PDF (atleta selecionado)"):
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

with col_btn_lote:
    chave_lote_atual = f"{ano}|{av}"

    # Filtro mudou desde o último lote -> descarta o progresso anterior
    if st.session_state.lote_chave != chave_lote_atual:
        st.session_state.lote_chave = chave_lote_atual
        st.session_state.lote_pendentes = None
        st.session_state.lote_feitos = {}
        st.session_state.lote_falharam = []
        st.session_state.lote_zip_pronto = None
        st.session_state.lote_qtd_gerados = 0

    if st.session_state.lote_pendentes is None and st.session_state.lote_zip_pronto is None:
        if st.button("📦 Gerar relatórios de TODOS os atletas (Ano/Avaliação atual)"):
            todos_atletas = sorted(
                df_avaliacao[
                    (df_avaliacao["Ano"] == ano) & (df_avaliacao["Av"] == av)
                ]["Nome"].dropna().unique()
            )
            st.session_state.lote_pendentes = todos_atletas
            st.session_state.lote_feitos = {}
            st.session_state.lote_falharam = []
            st.rerun()

    elif st.session_state.lote_pendentes:
        # Ainda tem atleta pra processar: faz só um GRUPO PEQUENO por vez
        # (ver TAMANHO_LOTE_RELATORIO_GERAL) e reinicia a página — isso
        # evita que a memória de todos os atletas se acumule numa única
        # chamada gigante, que era o que derrubava o app no Render.
        pendentes = st.session_state.lote_pendentes
        total = len(pendentes) + len(st.session_state.lote_feitos) + len(st.session_state.lote_falharam)
        ja_feitos = len(st.session_state.lote_feitos) + len(st.session_state.lote_falharam)

        st.progress(
            ja_feitos / total if total else 0,
            text=f"Gerando relatórios... {ja_feitos}/{total} atletas processados",
        )

        grupo_atual = pendentes[:TAMANHO_LOTE_RELATORIO_GERAL]
        resto = pendentes[TAMANHO_LOTE_RELATORIO_GERAL:]

        resultados, falharam = gerar_pdfs_lote_atletas(ano, av, grupo_atual)
        st.session_state.lote_feitos.update(resultados)
        st.session_state.lote_falharam.extend(falharam)
        st.session_state.lote_pendentes = resto
        st.rerun()

    else:
        # Todos os grupos foram processados — monta o zip final
        if st.session_state.lote_zip_pronto is None:
            buffer_zip = io.BytesIO()
            with zipfile.ZipFile(buffer_zip, "w", zipfile.ZIP_DEFLATED) as zf:
                for nome_arquivo, pdf_bytes in st.session_state.lote_feitos.items():
                    zf.writestr(nome_arquivo, pdf_bytes)
            buffer_zip.seek(0)
            st.session_state.lote_qtd_gerados = len(st.session_state.lote_feitos)
            st.session_state.lote_zip_pronto = buffer_zip.getvalue()
            st.session_state.lote_feitos = {}  # já foram pro zip, libera a memória
            gc.collect()

        st.download_button(
            label=f"⬇️ Baixar {st.session_state.lote_qtd_gerados} relatórios (.zip)",
            data=st.session_state.lote_zip_pronto,
            file_name=f"relatorios_{ano}_{av}.zip",
            mime="application/zip",
        )
        if st.session_state.lote_falharam:
            st.warning(
                "Não foi possível gerar o relatório de: "
                + ", ".join(st.session_state.lote_falharam)
                + " — tente gerar o PDF desses atletas individualmente."
            )
        if st.button("Gerar de novo"):
            st.session_state.lote_pendentes = None
            st.session_state.lote_feitos = {}
            st.session_state.lote_falharam = []
            st.session_state.lote_zip_pronto = None
            st.rerun()

with col_btn_geral:
    if st.button("📊 Gerar relatório geral (Ano/Avaliação atual)"):
        with st.spinner("Gerando relatório geral..."):
            st.session_state.geral_bytes = gerar_relatorio_geral_pdf(ano, av)
            st.session_state.geral_chave = f"{ano}|{av}"

    if st.session_state.geral_bytes is not None and st.session_state.geral_chave == f"{ano}|{av}":
        st.download_button(
            label="⬇️ Baixar relatório geral (.pdf)",
            data=st.session_state.geral_bytes,
            file_name=f"relatorio_geral_{ano}_{av}.pdf",
            mime="application/pdf",
        )
        st.caption(f"Uma linha por atleta, com os dados da avaliação Ano {ano} · {av}.")
    elif st.session_state.geral_bytes is not None:
        st.caption("O Ano/Avaliação mudou desde o último relatório gerado — clique de novo para atualizar.")

st.markdown("---")

# -----------------------
# MOBILIDADE
# -----------------------
st.subheader("Mobilidade")

with st.container(border=True):
    st.caption("O número menor e mais claro abaixo do valor mostra o resultado da avaliação anterior e, entre parênteses, a variação percentual. A linha escura no arco marca a nota de corte do teste.")
    render_gauges(figuras_mob)

st.markdown("---")

# -----------------------
# FLEXIBILIDADE
# -----------------------
st.subheader("Flexibilidade")

with st.container(border=True):
    st.caption("O número menor e mais claro abaixo do valor mostra o resultado da avaliação anterior e, entre parênteses, a variação percentual. A linha escura no arco marca a nota de corte do teste.")
    render_gauges(figuras_flex)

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
        col_corpo_frente, col_corpo_costas = st.columns(2)

        with col_corpo_frente:
            st.markdown("<p style='text-align:center; color:#52514E;'>Vista frontal</p>", unsafe_allow_html=True)
            st.plotly_chart(montar_figura_corpo(lesoes, "frente"), use_container_width=True, config={"displayModeBar": False})

        with col_corpo_costas:
            st.markdown("<p style='text-align:center; color:#52514E;'>Vista posterior</p>", unsafe_allow_html=True)
            st.plotly_chart(montar_figura_corpo(lesoes, "costas"), use_container_width=True, config={"displayModeBar": False})

        nao_localizadas = contar_lesoes_nao_localizadas(lesoes)
        if nao_localizadas:
            st.caption(
                f"{nao_localizadas} lesão(ões) não puderam ser localizadas automaticamente no "
                f"corpo (região não reconhecida)."
            )
