Dashboard Atletas
Dashboard em Streamlit com avaliações físicas dos atletas (mobilidade,
flexibilidade, z-score, SHT e lesões), lendo os dados de três planilhas do
Google Sheets.
⚠️ Ação necessária antes do próximo deploy: login por variável de ambiente
A senha antiga ficava escrita direto no código e por
isso ficou exposta publicamente no GitHub. O app agora lê usuário e senha
de variáveis de ambiente, então:
Troque a senha.
No Render: abra o serviço → Environment → Add Environment Variable
e adicione:
`DASHBOARD_USER` = ou o usuário que preferir
`DASHBOARD_PASSWORD` = a nova senha
Salve — o Render reinicia o serviço automaticamente com as novas variáveis.
Sem essas variáveis configuradas, o app mostra uma mensagem de erro na tela
de login em vez de travar silenciosamente.
Para rodar localmente:
```bash
export DASHBOARD_USER=fisiointer
export DASHBOARD_PASSWORD=sua_senha
pip install -r requirements.txt
streamlit run app.py
```
O que mudou nesta versão
Segurança: credenciais movidas para variáveis de ambiente.
Robustez: erros ao carregar as planilhas (fora do ar, coluna renomeada
etc.) agora mostram uma mensagem clara em vez de travar o app com um erro
técnico.
Layout redesenhado: todas as seções (Mobilidade, Flexibilidade,
Z-score, SHT, Lesões) continuam visíveis na mesma página, uma embaixo da
outra — sem abas, sem precisar clicar para trocar de visualização — só
organizadas em cartões, com um banner de cabeçalho mostrando o atleta
selecionado. Paleta nova sem nenhum tom de azul: vermelho (`#C8102E`),
preto, branco e cinza neutro — inclusive o tema global do Streamlit
(`.streamlit/config.toml`) foi ajustado para não usar azul em nenhum
componente (botões, seleção de campos etc.).
Variação embutida nos gauges: em vez de um gráfico de linha separado,
cada velocímetro de Mobilidade e Flexibilidade mostra o valor atual e,
ao lado, um número menor e mais claro (cinza) com a variação percentual
em relação à avaliação anterior do mesmo atleta. Os gauges ficaram um
pouco mais altos para esse número não ser cortado. O SHT usa o
indicador nativo de variação do Streamlit (`st.metric`) com a mesma
lógica. Quando é a primeira avaliação do atleta, não há número de
comparação.
Relatório em PDF: botão "Baixar relatório em PDF" logo abaixo do
cabeçalho, gerando um PDF com os valores de Mobilidade, Flexibilidade,
Z-score, SHT e a tabela de Lesões do atleta/avaliação selecionados,
incluindo a variação percentual de cada variável.
A tabela de Lesões continua removendo as mesmas colunas de antes
(Idade, Posição, Exame de imagem, Data da cirurgia, Tempo de lesão,
Prognóstico, Status) — isso não foi alterado.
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
#898781
Linhas de grade	
#E1E0D9

Nenhuma cor azul é usada em nenhum componente, gráfico ou elemento de interface — inclusive o tema do Streamlit foi configurado para isso em .streamlit/config.toml.
