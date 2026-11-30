# Automação de Certidões Empresariais

Aplicativo desktop em **Python (CustomTkinter)** para emissão de certidões negativas e consultas de fornecedores em **11 portais oficiais** (federais, estaduais e municipais), com log em tempo real, contadores visuais, organização de documentos em PDF por CNPJ/execução e histórico persistido em SQLite.

> **Status:** As emissões simuladas foram descontinuadas para uso em produção. Cada serviço em `automacao_certidoes/config/certidoes.json` opera em modo real (`"modo": "implementada"`) ou aguardando configuração (`"modo": "pendente"`). Todos os portais possuem links diretos na interface e automações via Playwright Chromium.

---

## 🏛️ Portais Oficiais Integrados

### Certidões e Consultas Principais (Padrão)

| ID | Órgão | Serviço / Certidão | Tipo | Link Oficial |
|---|---|---|:---:|---|
| `receita_federal` | Receita Federal do Brasil | Débitos e Dívida Ativa da União | Certidão | [Acessar Portal](https://servicos.receitafederal.gov.br/servico/certidoes/#/home/cnpj) |
| `cgu` | Controladoria-Geral da União | Certidões e Consultas (PJ) | Certidão | [Acessar Portal](https://certidoes.cgu.gov.br/) |
| `cndt` | Tribunal Superior do Trabalho | Certidão Negativa de Débitos Trabalhistas | Certidão | [Acessar Portal](https://cndt-certidao.tst.jus.br/) |
| `sefaz_ba` | SEFAZ Bahia | Certidão de Débitos Tributários Estaduais | Certidão | [Acessar Portal](https://servicos.sefaz.ba.gov.br/sistemas/DSCRE/Modulos/Publico/EmissaoCertidao.aspx) |
| `comprasnet_ba` | Governo do Estado da Bahia | Consulta de Fornecedores com Penalidades | Consulta | [Acessar Portal](https://www.comprasnet.ba.gov.br/inter/system/Fornecedor/FornecedorComPenalidade.asp) |
| `tjba_fornecedores` | Tribunal de Justiça da Bahia | Consulta de Fornecedores Sancionados | Consulta | [Acessar Portal](https://www7.tjba.jus.br/pjlcnet/relatorio/fornecedores_sancionados.wsp) |
| `caixa_fgts` | Caixa Econômica Federal | Certificado de Regularidade do FGTS (CRF) | Certidão | [Acessar Portal](https://consulta-crf.caixa.gov.br/consultacrf/pages/consultaEmpregador.jsf) |
| `tcu_inidoneos` | Tribunal de Contas da União | Certidão de Inidôneos | Certidão | [Acessar Portal](https://certidoes.apps.tcu.gov.br/emitir-certidao-inidoneos) |
| `tjba_primeiro_grau` | Tribunal de Justiça da Bahia | Certidões Judiciais de 1º Grau | Certidão | [Acessar Portal](https://portalcertidoes.tjba.jus.br/#/primeirograu) |

### ⚡ Certidões Opcionais (Adicionais)

| ID | Órgão | Serviço / Certidão | Tipo | Link Oficial |
|---|---|---|:---:|---|
| `cnd_vila_velha` | Prefeitura de Vila Velha | Certidão Municipal de Vila Velha ES | Certidão | [Acessar Portal](https://tributacao.vilavelha.es.gov.br/tbw/loginWeb.jsp?execobj=ServicosWebSite&tab=tabCertNegCont) |
| `sefaz_es` | SEFAZ Espírito Santo | Certidão Estadual do Espírito Santo | Certidão | [Acessar Portal](https://sefaz.es.gov.br/emissao-de-certidoes) |

---

## ✨ Funcionalidades

- **Interface Gráfica Moderna:** Desenvolvida em CustomTkinter com modo escuro nativo e alta responsividade.
- **Seção de Certidões Opcionais:** Área dedicada no painel de seleção para documentos específicos municipais e estaduais (Vila Velha e SEFAZ-ES).
- **Controle Flexível de Seleção:**
  - `Selecionar todas`: Marca todos os itens (principais e opcionais).
  - `Apenas principais`: Marca somente as certidões e consultas obrigatórias padrão.
  - `Marcar / Desmarcar opcionais`: Atalho dedicado no card de certidões opcionais.
  - `Desmarcar todas`: Limpa a seleção.
- **Resolução Manual de CAPTCHAs:** Pausa automática da automação sem perda de sessão para que o usuário resolva desafios pontuais no navegador aberto, com retoma transparente na interface.
- **Salvamento e Validação de Documentos:** Geração e download de PDFs oficiais validados, armazenados por CNPJ e carimbo de data/hora (`documentos/<CNPJ>/<DATA_HORA>/`).
- **Histórico Persistente em SQLite:** Registro completo de todas as execuções, tempo de resposta, mensagens de status e erros de cada órgão.

---

## 🚀 Instalação e Configuração

### Pré-requisitos
- Python 3.10+ instalado.
- Acesso à internet para consulta aos portais públicos.

### Passo a passo

```bash
# 1. Clonar o repositório
git clone https://github.com/SEU-USUARIO/SEU-REPOSITORIO.git
cd automacao_certidoes1.2

# 2. Criar e ativar o ambiente virtual
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux / macOS

# 3. Instalar as dependências do projeto
pip install -r requirements.txt

# 4. Instalar o navegador Chromium utilizado pelo Playwright
playwright install chromium
```

---

## 🖥️ Como Executar

Execute o script inicial:
```bash
python main.py
```
*(Ou utilize o executável `iniciar.bat` no Windows).*

Na interface:
1. Digite o CNPJ da empresa (formatação automática e validação de dígitos verificadores).
2. Selecione as certidões desejadas (use os botões de seleção rápida se preferir).
3. Clique em **▶ Processar itens selecionados**.
4. Acompanhe o log detalhado e os contadores em tempo real.
5. Acesse os PDFs gerados pelo botão **Abrir pasta de documentos** ou consulte execuções anteriores em **Consultar histórico**.

---

## 🔍 Inspeção e Diagnóstico dos Portais

O projeto inclui um utilitário técnico para verificar conectividade, latência, tempo de resposta e mapear formulários de CNPJ e proteções anti-bot em todos os portais:

```bash
# Inspecionar todos os portais (HTTP + Playwright Browser + Screenshots):
python inspecionar_portais.py

# Apenas checagem rápida de HTTP/SSL:
python inspecionar_portais.py --mode http

# Inspecionar um portal específico:
python inspecionar_portais.py --service cnd_vila_velha
```

Os relatórios detalhados (`relatorio_inspecao.md`, `relatorio_inspecao.json`) e capturas de tela são salvos automaticamente em `documentos/inspecao/`.

---

## 🧪 Testes Automatizados

A suíte de testes cobre a validação de CNPJ, carregamento de configurações, persistência no banco SQLite, orquestração de falhas e componentes da interface gráfica:

```bash
pytest
```

---

## 📁 Estrutura do Projeto

```text
automacao_certidoes1.2/
├── automacao_certidoes/
│   ├── config/              # certidoes.json (URLs e metadados) e settings.json
│   ├── core/                # Regras de negócio, modelos, validação de CNPJ e orquestrador
│   ├── data/                # Banco de dados SQLite com histórico de execuções
│   ├── documentos/          # PDFs emitidos por execução e relatórios de inspeção
│   ├── gui/                 # Interface CustomTkinter (MainWindow, componentes e histórico)
│   ├── integrations/        # Módulos de automação por portal (Playwright)
│   ├── logs/                # Arquivos de log de execução
│   ├── scripts/             # Script técnico de inspeção de portais
│   ├── services/            # Serviços de log e persistência do histórico
│   └── tests/               # Testes unitários e de integração (pytest)
├── iniciar.bat              # Atalho de inicialização rápida
├── inspecionar_portais.py   # Ponto de entrada do script de diagnóstico
├── main.py                  # Ponto de entrada da aplicação
├── README.md                # Documentação principal do repositório
└── requirements.txt         # Dependências do projeto
```

---

## 🛡️ Resolução de CAPTCHA

O navegador Chromium é inicializado em janela visível (`headless: false` por padrão) para permitir que o usuário resolva eventuais desafios de segurança (como o campo de caracteres do TST/CNDT).

Quando a automação detecta a necessidade de intervenção humana:
1. Uma notificação é apresentada na interface gráfica.
2. O usuário resolve o desafio diretamente na janela aberta do portal no navegador.
3. Clica em **Concluir e continuar** na interface para que a automação prossiga a partir daquela etapa sem reiniciar.
