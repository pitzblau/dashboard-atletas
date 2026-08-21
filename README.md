Avaliações
Dashboard em Streamlit com avaliações físicas dos atletas (mobilidade,
flexibilidade, z-score, SHT e lesões), lendo os dados de três planilhas do
Google Sheets.
⚠️ Ação necessária antes do próximo deploy: login por variável de ambiente
A senha antiga (`fisiointer` / `1909`) ficava escrita direto no código e por
isso ficou exposta publicamente no GitHub. O app agora lê usuário e senha
de variáveis de ambiente, então:
Troque a senha (não reaproveite `1909`).
No Render: abra o serviço → Environment → Add Environment Variable
e adicione:
`DASHBOARD_USER` = ou o usuário que preferir
`DASHBOARD_PASSWORD` = a nova senha
Salve — o Render reinicia o serviço automaticamente com as novas variáveis.
Sem essas variáveis configuradas, o app mostra uma mensagem de erro na tela
de login em vez de travar silenciosamente.
Para rodar localmente:
```bash
export DASHBOARD_USER=
export DASHBOARD_PASSWORD=sua_senha
pip install -r requirements.txt
streamlit run app.py
```
Escudo do clube
Para o escudo aparecer na barra lateral, no cabeçalho e no PDF, adicione ao
repositório um arquivo PNG (fundo transparente, de preferência) no caminho:
```
assets/escudo.png
```
Sem esse arquivo o app funciona normalmente, só não mostra a imagem do
escudo (fica só o texto "Sport Club Internacional: Avaliações").
O que mudou nesta versão
Segurança: credenciais movidas para variáveis de ambiente.
Robustez: erros ao carregar as planilhas (fora do ar, coluna renomeada
etc.) agora mostram uma mensagem clara em vez de travar o app com um erro
técnico.
Nome e identidade: título trocado para "Sport Club Internacional:
Avaliações" (barra lateral e aba do navegador), com espaço reservado para
o escudo do clube (veja a seção acima).
Layout: todas as seções (Mobilidade, Flexibilidade, Z-score, SHT,
Lesões) continuam visíveis na mesma página, uma embaixo da outra — sem
abas — organizadas em cartões, com banner de cabeçalho mostrando o
atleta selecionado. Paleta sem nenhum tom de azul: vermelho (`#C8102E`),
preto, branco e cinza neutro, inclusive no tema global do Streamlit
(`.streamlit/config.toml`).
Gauges maiores (2 por linha): os velocímetros de Mobilidade e
Flexibilidade ficaram mais largos — com 4 (ou 3) por linha, a etiqueta
do fim da escala (ex: "100") estava sendo cortada na lateral. Agora,
com 2 por linha e mais espaço nas margens, o valor atual e a variação
percentual (número menor, cinza claro, ao lado do valor) aparecem
completos.
Radar do Z-score mais limpo: removidos os números da escala interna
(0, 0.5, 1…), mantendo só as linhas de grade e o preenchimento — como
pedido, só o visual já comunica a informação.
Relatório em PDF fiel ao site: o botão "Baixar relatório em PDF"
agora gera um PDF com os mesmos gráficos exibidos na tela (os
velocímetros e o radar são exportados como imagem, não só em texto),
além da tabela de Lesões — visualmente parecido com o dashboard.
A tabela de Lesões continua removendo as mesmas colunas de antes
(Idade, Posição, Exame de imagem, Data da cirurgia, Tempo de lesão,
Prognóstico, Status) — isso não foi alterado.
Nova dependência: kaleido
O PDF agora exporta os gráficos Plotly como imagem, o que exige o pacote
`kaleido` (já incluído no `requirements.txt`). Ele baixa um motor de
renderização durante a instalação, então o primeiro deploy após essa
mudança pode demorar um pouco mais que o normal no Render — é esperado.
Paleta de cores usada
Papel	Cor
Destaque / marca (barra do gauge, banner)	`#C8102E` (vermelho)
Texto principal	`#0B0B0B`
Texto secundário	`#52514E`
Texto auxiliar (variação %)	`#898781`
Linhas de grade	`#E1E0D9`
Nenhuma cor azul é usada em nenhum componente, gráfico ou elemento de
interface — inclusive o tema do Streamlit foi configurado para isso em
`.streamlit/config.toml`.
