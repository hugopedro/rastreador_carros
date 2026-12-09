# rastreador_carros

Sistema completo em Python + painel estático (`index.html`) para rastrear, filtrar, auditar mecanicamente e ranquear os melhores carros usados de **R$ 22.000 a R$ 68.000** (incluindo aba dedicada **Até R$ 35 mil + negociáveis até R$ 38k** e **Até R$ 53 mil**) à venda em **Santos, Baixada Santista, ABC Paulista e SP Sul (corredor Imigrantes/Anchieta)**.

---

## Como o sistema monta o catálogo completo (Arquitetura do Rastreamento)

```text
[1. Coleta ao vivo]                   [2. Auditoria & Score]                [3. Publicação]
tracker/collectors.py                 tracker/scorer.py                     tracker/publisher.py
 ├── HTTP + BeautifulSoup              ├── Filtro geográfico                 ├── data/raw_listings.json
 │   ├── Grupo Comeri (Litoral SP)     │   (Santos, Baixada, ABC/SP Sul)     ├── data/cars.json
 │   ├── Vila dos Carros (Santos/PG)   ├── Filtro anti-ciladas               └── index.html (sync + fetch)
 │   └── Boqueirão Veículos (Santos)   │   (PowerShift, Dualogic, I-Motion,
 └── Playwright SPA (opcional)         │    AL4 pré-2018, motos, luxo antigo)
     ├── Absoluta Chevrolet (Litoral)  ├── Classificador de motor
     ├── Grupo Sinal (ABC / SP Sul)    │   (corrente vs. correia banhada)
     ├── Reauto / 313 / Ponto Com      └── Nota técnica 0 a 10
     └── Auto Esporte (São Vicente)        (ano, km, câmbio, folga no teto)
```

### 1. Coleta de estoques reais (`tracker/collectors.py`)

O rastreador trabalha em **duas camadas** e respeita bloqueios anti-bot:

- **Camada HTTP direta (`BeautifulSoup`, sem precisar de navegador):**
  - **Grupo Comeri** (`grupocomeri.com.br/estoque/seminovos`): concessionárias oficiais VW, Nissan e Omoda em Santos, Guarujá, Praia Grande, Itanhaém e Peruíbe.
  - **Vila dos Carros** (`viladoscarros.com.br`): shopping de automóveis em Santos (`location[]=1`) e Praia Grande (`location[]=2`), ordenado por menor preço.
  - **NaPista** (`napista.com.br`): catálogo SSR de multimarcas na Baixada Santista (Santos, São Vicente, Guarujá, Praia Grande, Itanhaém, Peruíbe) e ABC Paulista (Diadema, São Bernardo, Santo André, São Caetano) para a faixa econômica (até R$ 38 mil), com enriquecimento de descrição, opcionais (ar-condicionado) e FIPE.
  - **Boqueirão Veículos** (`boqueiraoveiculos.com.br`) e **Prestes Multimarcas** (`prestesmultimarcas.com.br`).
- **Camada SPA via Playwright (`--with-browser`):**
  - **Absoluta Chevrolet** (Santos, Guarujá e Praia Grande).
  - **Grupo Sinal** (Diadema/ABC e unidades do corredor Imigrantes/Anchieta em SP Zona Sul).
  - **Lojas AutoConf:** Reauto Veículos (Santos), 313 Multimarcas (Santos), Ponto Com Automóveis (Santos) e Auto Esporte Multimarcas (São Vicente).
- **Respeito a proteção anti-bot (OLX, Webmotors, Mercado Livre):**
  - Quando uma fonte responde com `HTTP 403` ou desafio anti-bot/CAPTCHA, o coletor **pula imediatamente** sem tentar burlar. No `index.html`, essas plataformas aparecem no bloco **Radar OLX e portais** com links pré-filtrados para Santos, Baixada Santista e ABC.

### 2. Motor de filtro anti-ciladas e pontuação (`tracker/scorer.py`)

Todos os anúncios brutos coletados passam por regras determinísticas definidas em `tracker/config.py` e `tracker/scorer.py`:

- **Rejeição automática (barrados):**
  - Câmbios problemáticos: `PowerShift` (incluindo Ford EcoSport/Fiesta/Focus automáticos pré-2018 mesmo sem o nome no título), `Dualogic` (incluindo Fiat compactos automáticos pré-2018), `I-Motion` (incluindo VW compactos automáticos pré-2018), `Easytronic`, automatizados monoembreagem, PSA automáticos pré-2018 (`AL4`/`BVA`) e Renault Sandero/Logan/Duster automáticos pré-2018 sem CVT (`DP0/AL4` e `Easy'R`).
  - Motos/scooters (ex.: Comeri Suzuki Motos, Dafra, Zontes, Yamaha, Honda CG/XR), utilitários comerciais pesados, modelos antigos (`< 2010` até R$ 38 mil; `< 2013` acima de R$ 38 mil), versões básicas sem ar-condicionado quando informadas na ficha, anúncios com passagem por leilão/sinistro/repasse sem garantia, lojas com pegadinha de "preço = entrada + financiamento" (ex.: Lions Seminovos), quilometragem acima de `150.000 km` e importados premium antigos ("resto de rico").
  - Cidades fora do raio prático de quem mora em Santos (ex.: Taubaté, Campinas, Limeira, Indaiatuba, Sorocaba).
- **Inteligência mecânica e antifraude de hodômetro:**
  - Reconhece motores com **corrente de comando** (Hyundai Gamma/Kappa/TGDI, Nissan HR16DE/MR20DE, Honda i-VTEC, Toyota Dual VVT-i, Fiat/Citroën Firefly, Renault SCe, GM 1.4 Turbo Ecotec) e dá bônus de confiabilidade.
  - Detecta motores com **correia dentada banhada a óleo** (Chevrolet Onix/Tracker 1.0 2020+, Ford Ka 1.5 Dragon 2019+ e Ford Ka 1.0 3C Ti-VCT 2015+), aplica penalidade no score e gera alerta obrigatório no card exigindo comprovação de óleo homologado.
  - Detecta **quilometragem anômala / suspeita de erro de digitação ou adulteração** (veículos com `>= 5` anos e média `< 3.000 km/ano`, ou `>= 3` anos com `< 5.000 km`), remove o bônus automático de baixa KM, impede que assumam o `#1`, adiciona o selo `Verificar KM (suspeita)` e gera roteiro de verificação no card.
  - Distingue **Peugeot/Citroën 2018+ com câmbio japonês Aisin EAT6 (6 marchas)** do antigo AL4.
- **Classificação geográfica para Santos:**
  - Mapeia cidade/bairro em `santos` (0 min), `baixada` (São Vicente 10 min, Guarujá 15 min via balsa, Praia Grande 20 min, Itanhaém/Peruíbe 50-60 min) e `abc_sp` (Diadema 40 min, Saúde 48 min, Indianópolis 55 min subindo a Imigrantes).

### 3. Exportação e painel interativo (`tracker/publisher.py` + `index.html`)

- Gera `data/raw_listings.json` (dump bruto + log de carros barrados e motivos) e `data/cars.json` (ranking pronto para o frontend).
- Quando hospedado em HTTP (ex.: **GitHub Pages**), o `index.html` carrega `data/cars.json` automaticamente; quando aberto localmente via `file://`, usa o snapshot embutido em `FALLBACK_CARS`.

---

## Estrutura do projeto

```text
rastreador_carros/
├── index.html                        # Painel interativo (filtros, comparador 3x, tema claro/escuro, checklist)
├── run_tracker.py                    # CLI principal do rastreador
├── requirements.txt                  # Dependências Python
├── tracker/
│   ├── config.py                     # Regras de preço, cidades aceitas/excluídas, blacklist e motores
│   ├── models.py                     # Modelos tipados (RawListing, ScoredCar)
│   ├── collectors.py                 # Coletores HTTP (BeautifulSoup) + SPA opcional (Playwright)
│   ├── scorer.py                     # Filtro anti-ciladas, detector de motor/câmbio e ranking técnico
│   └── publisher.py                  # Exporta JSON e sincroniza index.html
├── data/
│   ├── cars.json                     # Ranking auditado servido ao index.html
│   └── raw_listings.json             # Última coleta bruta + log de rejeições
├── tests/
│   └── test_scorer.py                # Testes unitários das regras mecânicas e geográficas
└── .github/workflows/
    └── update-cars.yml               # GitHub Actions (execução manual ou diária)
```

---

## Como rodar localmente

```bash
pip install -r requirements.txt

# 1. Rodar coleta rápida (fontes HTTP: Comeri, Vila dos Carros, Boqueirão e NaPista) mantendo todos os válidos (R$ 22k a R$ 68k)
python run_tracker.py --max-price 68000 --top 0 --sync-html

# 2. (Opcional) Rodar coleta completa incluindo lojas SPA (Absoluta, Sinal, Reauto, 313, Auto Esporte SV)
pip install playwright
playwright install chromium
python run_tracker.py --max-price 68000 --top 0 --with-browser --sync-html

# 3. Rodar os testes unitários
python -m unittest discover -s tests -v
```

## Publicação (GitHub Pages + Atualização Automática)

1. Ative o **GitHub Pages** em *Settings > Pages > Source: Deploy from a branch (`main` / `/ (root)`)*.
2. O workflow [update-cars.yml](.github/workflows/update-cars.yml) pode ser disparado manualmente na aba **Actions** (ou roda todo dia às 09h BRT) para atualizar `data/cars.json` e `index.html`.
