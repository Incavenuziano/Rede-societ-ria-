# Rede Societária — Inteligência Competitiva em Licitações

> Sistema de inteligência competitiva para detectar relações suspeitas entre fornecedores que disputam licitações públicas brasileiras (PNCP). Detecta sócios comuns, endereços compartilhados, telefones idênticos e padrões de rodízio — red flags clássicas de cartel/conluio.

**Status:** protótipo funcional rodando localmente — 2026-05-20.

---

## Para que serve

A [Araticum](https://araticumcomercio.com.br) é uma microempresa (ME) que disputa pregões eletrônicos no Brasil. Ferramentas comerciais de inteligência competitiva (Cortex, Bigboost, ConsultaSocio) custam caro. Este projeto entrega o mesmo valor usando **APIs públicas gratuitas + grafo open-source**.

Perguntas que o sistema responde:

1. **Quem ganha o quê?** — Cluster de vencedores por CATMAT, órgão, UF, faixa de valor
2. **Empresas X, Y, Z que sempre aparecem juntas têm vínculo escondido?** — Sócios em comum 2-3 níveis acima
3. **Vencedor habitual do órgão tem ligação com servidor público?** — Cruza QSA + dados eleitorais (TSE)
4. **Há padrão de rodízio?** — Múltiplos pregões do mesmo órgão sempre rodando entre o mesmo trio

---

## Arquitetura

```
[Banco PNCP / Homologações]
        ↓ (lista de CNPJs vencedores)
[Enriquecimento via API]  ←→  BrasilAPI (sócios, CNAEs, endereço)
        ↓                     ReceitaWS (fallback)
[Grafo NetworkX]              Minha Receita (cuducos)
   PJ ↔ PF (sócios)
   PJ ↔ PJ (endereço comum)
        ↓
[Detector de Red Flags]
   - sócio comum entre 2+ empresas
   - endereço idêntico
   - telefone idêntico
   - cluster de vencedores recorrentes
        ↓
[Saídas]
   - relatório markdown executivo
   - JSON compatível com rede-cnpj (visualização)
   - alertas WhatsApp (futuro)
```

### Decisão arquitetural: API > dump

Avaliei baixar o **dump completo da Receita Federal** (~100GB, processamento mensal de várias horas) vs bater API por CNPJ.

**Optei por APIs públicas** porque:
- Os CNPJs de interesse são **milhares**, não milhões
- Sem 100GB de disco, sem cron de atualização mensal
- BrasilAPI é gratuita, sem chave, rate-limit razoável (~3 req/s)
- Enriquece sob demanda, só o que importa

Se a operação crescer e bater rate-limit, migrar para dump local fica como fase 2.

Ver detalhes em [`docs/IDEIA-COMPLETA.md`](docs/IDEIA-COMPLETA.md).

---

## Quick start

### Requisitos

- Python 3.10+
- `networkx` (única dep externa)

### Instalação

```bash
git clone git@github.com:Incavenuziano/Rede-societ-ria-.git
cd Rede-societ-ria-
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Uso

```bash
# Modo CLI direto
python3 src/inteligencia_rede.py --cnpjs 62762410000127 60872504000123 33000167000101

# Ou via arquivo
python3 src/inteligencia_rede.py --arquivo examples/cnpjs_exemplo.txt
```

### Saídas em `out/`

| Arquivo | Descrição |
|---|---|
| `enriquecimento.json` | Dados brutos por CNPJ (BrasilAPI completo) |
| `grafo.json` | Formato `{no, ligacao}` — importável no [rede-cnpj](https://github.com/rictom/rede-cnpj) |
| `red_flags.md` | Relatório executivo com flags por severidade |

---

## Red flags implementadas

| Tipo | Severidade | Lógica |
|---|---|---|
| `socio_comum` | média (2 empresas) / alta (3+) | Mesmo CPF parcial + nome em QSA de múltiplas empresas |
| `endereco_comum` | alta | Logradouro + número + complemento + CEP idênticos |
| `telefone_comum` | alta | DDD + telefone exato em 2+ empresas |

Ver `src/inteligencia_rede.py` para detalhes de implementação.

---

## Smoke test (validação)

Executado com 3 CNPJs reais sem vínculo entre si:

| CNPJ | Razão Social | Porte |
|---|---|---|
| 62762410000127 | Araticum Comércio e Serviços Especializados | ME |
| 60872504000123 | Itaú Unibanco Holding | DEMAIS |
| 33000167000101 | Petrobras | DEMAIS |

**Resultado:**
- 76 nós (3 PJ + 73 PF sócios)
- 73 arestas
- **0 red flags** (esperado — empresas sem vínculo)
- Tempo: ~5 segundos

Ver `examples/red_flags_smoke.md` para o relatório completo.

---

## Roadmap

| Fase | Descrição | Status |
|---|---|---|
| **1** | CLI básica + 3 red flags + export JSON rede-cnpj | ✅ entregue |
| **2** | Integração PNCP automática (`--pncp-licitacao ID`) | 🔜 próximo |
| **3** | Cache SQLite com TTL 30 dias | 🔜 |
| **4** | Análise temporal (taxa de vitória, % desconto, especialização) | 📋 |
| **5** | Alertas WhatsApp integrados ao resumo PNCP diário | 📋 |
| **6** | Camadas extras: CGU, TSE, TCE, CEIS, CEPIM, CNEP, PGFN | 📋 |
| **7** | Dashboard web custom (heatmap UF, timeline, score) | 📋 |
| **8** | ML — detecção de cartel por embedding de propostas | 🤔 |

---

## Limites éticos e jurídicos

- **Dados públicos** — QSA da Receita é dado público; CPF parcial idem
- **LGPD** — não persistir QSA além do necessário
- **Não publicar acusação** — sistema gera **indicadores**, não acusações. Conclusão sobre conluio cabe a TCU/CGU/MP
- **Uso interno** — alertas servem pra decidir disputar/impugnar/denunciar, não para publicação

---

## Repos de referência

| Repo | Estrelas | Uso |
|---|---|---|
| [`rictom/rede-cnpj`](https://github.com/rictom/rede-cnpj) | 326⭐ | UI de visualização de grafos societários |
| [`okfn-brasil/serenata-de-amor`](https://github.com/okfn-brasil/serenata-de-amor) | 4.5k⭐ | Detecção de anomalias em gastos públicos |
| [`okfn-brasil/querido-diario`](https://github.com/okfn-brasil/querido-diario) | 1.3k⭐ | Editais municipais fora do PNCP |
| [`cuducos/minha-receita`](https://github.com/cuducos/minha-receita) | 1.5k⭐ | API CNPJ alternativa |
| [`vlasvlasvlas/buenosaires_ocds_redflags`](https://github.com/vlasvlasvlas/buenosaires_ocds_redflags) | — | Regras portáveis de red flag (OCDS) |
| [`open-contracting/standard`](https://github.com/open-contracting/standard) | 150⭐ | Padrão OCDS internacional |
| [`tjsasakifln/SmartLic`](https://github.com/tjsasakifln/SmartLic) | — | Concorrente direto BR — monitorar |
| [`rictom/cnpj-sqlite`](https://github.com/rictom/cnpj-sqlite) | — | Pipeline dump Receita → SQLite |

---

## Estrutura do repo

```
.
├── README.md                  # este arquivo
├── LICENSE                    # MIT
├── requirements.txt           # dependências Python
├── .gitignore
├── src/
│   └── inteligencia_rede.py   # script principal (~270 linhas)
├── docs/
│   └── IDEIA-COMPLETA.md      # documento estratégico completo
├── examples/
│   ├── cnpjs_exemplo.txt
│   ├── enriquecimento_smoke.json
│   ├── grafo_smoke.json
│   └── red_flags_smoke.md
└── out/                       # gerado pelo script (vazio no repo)
```

---

## Licença

MIT — ver [`LICENSE`](LICENSE).

---

## Contato

- **Araticum Comércio e Serviços Especializados Ltda** (CNPJ 62.762.410/0001-27)
- Brasília/DF — Brasil
- Email: `adm@araticumcomercio.com.br`

---

*Repositório privado. Distribuição interna apenas.*
