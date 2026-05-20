---
data: 2026-05-20
tipo: ideia-futura
status: prototipo-funcional
tags: [araticum, licitacao, inteligencia-competitiva, ideia, rede-cnpj, grafo, antifraude]
relacionado: [[Araticum]], [[MOC-Araticum]], [[MOC-Licitacoes]]
---

# Ideia — Inteligência de Rede Societária para Licitações 🌿

tags: #ideia #araticum #licitacao #inteligencia-competitiva #grafo #antifraude
data: 2026-05-20
status: protótipo funcional rodando localmente

## Resumo executivo

Sistema de **inteligência competitiva** para detectar relações suspeitas entre fornecedores que disputam licitações públicas — sócios comuns, endereços compartilhados, telefones idênticos, padrões de rodízio. Acelera due diligence e levanta red flags de cartel/conluio em pregões do PNCP.

**Estado atual:** protótipo funcional rodando localmente. Falta integração automática com pipeline PNCP e cache persistente.

---

## Problema que resolve

O [[Araticum Radar]] já capta oportunidades abertas e calcula propostas, mas **não sabe quem são nossos concorrentes** nem se há comportamento suspeito entre eles. Perguntas em aberto:

- Quem ganha o quê (por CATMAT, órgão, UF, faixa de valor)?
- Empresas X, Y, Z que sempre aparecem juntas em pregões têm vínculo escondido?
- Vencedor habitual de órgão tem ligação com servidor público?
- Há padrão de "rodízio" entre fornecedores aparentemente independentes?

Ferramentas comerciais que fazem isso (Cortex Intelligence, Bigboost, ConsultaSocio) custam caro. Buscamos solução open-source + APIs gratuitas.

---

## Arquitetura proposta

### Camadas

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
   - JSON compatível com rede-cnpj (viz)
   - alertas WhatsApp (futuro)
```

### Decisão arquitetural: API em vez de dump

Considerei baixar o **dump completo da Receita Federal** (~100GB, processamento mensal de várias horas) ao invés de bater API por CNPJ.

**Optei por APIs** porque:
- Nossos CNPJs de interesse são **milhares**, não milhões
- Sem 100GB de disco, sem cron de atualização mensal
- BrasilAPI é gratuita, sem chave, rate-limit razoável (~3 req/s)
- Enriquece sob demanda, só o que importa

Se a operação crescer e bater rate-limit, migrar para dump local fica como fase 2.

---

## Componentes já entregues (2026-05-20)

### 1. rede-cnpj instalado localmente

- Repo: https://github.com/rictom/rede-cnpj (326⭐)
- Path local: `~/claudeclaw/tools/rede-cnpj/`
- venv isolado em `.venv/`
- Rodando em **http://100.65.45.58:5000/rede/** (acessível via Tailscale)
- Fix aplicado: `rede.py:738` mudado de `debug=True` para `debug=False, use_reloader=False`
- Bases de teste embutidas (nomes embaralhados) — só pra validar UI

### 2. Script híbrido `inteligencia_rede.py`

- Path: `~/claudeclaw/agents/araticum/src/inteligencia_rede.py`
- ~270 linhas, deps: `networkx` (BrasilAPI via urllib stdlib)
- CLI:
  ```bash
  python3 src/inteligencia_rede.py --cnpjs 11111111000111 22222222000122
  python3 src/inteligencia_rede.py --arquivo cnpjs_pregao.txt
  ```
- Saídas em `out/`:
  - `enriquecimento.json` — dados brutos por CNPJ
  - `grafo.json` — formato `{no, ligacao}` compatível com rede-cnpj
  - `red_flags.md` — relatório executivo

### 3. Red flags implementadas

| Tipo | Severidade | Lógica |
|---|---|---|
| `socio_comum` | média (2 empresas) / alta (3+) | Mesmo CPF parcial+nome em QSA de múltiplas empresas |
| `endereco_comum` | alta | logradouro + número + complemento + CEP idênticos |
| `telefone_comum` | alta | DDD+telefone exato em 2+ empresas |

### 4. Smoke test validado

Rodado com Araticum + Petrobras + Itaú:
- 76 nós (3 PJ + 73 PF)
- 73 arestas
- 0 red flags (esperado — empresas sem vínculo entre si)
- Tempo: ~5 segundos

---

## Roadmap (próximas iterações)

### Fase 2 — Integração PNCP automática

```bash
python3 src/inteligencia_rede.py --pncp-licitacao "ID_PREGAO"
```

Comportamento: script consulta API PNCP `/contratacoes/{id}/resultados`, extrai todos os CNPJs participantes (não só vencedor — também perdedores), enriquece e analisa o **grupo inteiro do pregão**. Cartel só aparece olhando o conjunto.

### Fase 3 — Cache SQLite

- Tabela `enriquecimento_cache (cnpj PK, payload jsonb, consultado_em timestamp)`
- TTL configurável (default 30 dias)
- Reduz chamadas BrasilAPI para CNPJs recorrentes

### Fase 4 — Análise temporal (histórico)

Cruzar com banco de homologações:
- Taxa de vitória por CNPJ
- % de desconto médio vs valor estimado
- Especialização por CATMAT/CATSER
- "Vencedor único do órgão" (1 fornecedor leva >70% dos pregões de 1 órgão)

### Fase 5 — Alertas no WhatsApp

Integrar com o resumo diário do PNCP:
```
⚠️ ALERTA REDE — Pregão 123/2026 (SECTI/DF)
3 participantes têm sócio em comum:
- Empresa A (CNPJ X)
- Empresa B (CNPJ Y)
- Empresa C (CNPJ Z)
Sócio: JOÃO DA SILVA (CPF ***123.456-**)
Risco: rodízio de propostas
```

### Fase 6 — Camadas extras (data sources)

- **Portal Transparência CGU** — recebimentos do governo federal por favorecido
- **TSE** — doações de campanha
- **TCE/SP** (já integrado pelo rede-cnpj) — pagamentos municipais
- **CEIS/CEPIM/CNEP** — sanções e impedimentos
- **PGFN** — dívida ativa

### Fase 7 — Visualização web custom

A UI do rede-cnpj é genérica. Construir dashboard próprio:
- Heatmap de UFs com maior risco
- Timeline de pregões por concorrente
- Score de risco por licitação (composição de flags)
- Drill-down: clica no flag → vê grafo

---

## Repos de referência (descoberta 2026-05-20)

Catalogados na sessão. Relevantes para evolução:

| Repo | Estrelas | Uso |
|---|---|---|
| `rictom/rede-cnpj` | 326⭐ | UI visualização (instalado) |
| `okfn-brasil/serenata-de-amor` | 4.5k⭐ | Detecção de anomalias em gastos |
| `okfn-brasil/querido-diario` | 1.3k⭐ | Editais municipais fora do PNCP |
| `cuducos/minha-receita` | 1.5k⭐ | API CNPJ alternativa |
| `vlasvlasvlas/buenosaires_ocds_redflags` | — | Regras portáveis de red flag (OCDS) |
| `open-contracting/standard` | 150⭐ | Padrão OCDS internacional |
| `tjsasakifln/SmartLic` | — | Concorrente direto BR — monitorar |
| `rictom/cnpj-sqlite` | — | Pipeline dump Receita → SQLite |

---

## Decisões registradas

1. **API > dump** — BrasilAPI cobre demanda atual. Migrar para dump local só se rate-limit virar gargalo.
2. **NetworkX > Neo4j** — começamos com grafo em memória (suficiente para milhares de nós). Neo4j só se precisarmos queries complexas tipo "menor caminho entre CPF X e órgão Y".
3. **Visualização via rede-cnpj > UI custom** — reaproveitar a UI pronta. Construir custom só na Fase 7.
4. **Sem ML por ora** — red flags determinísticas (sócio igual, endereço igual). ML/embedding (detecção de cartel por padrão de proposta) fica como Fase 8+.

---

## Limites éticos e jurídicos

- **Dados públicos** — QSA da Receita é dado público; CPF parcial idem
- **Não armazenar** — não persistir QSA além do necessário, respeitar LGPD
- **Não publicar acusação** — sistema gera **indicadores**, não acusações. Conclusão sobre conluio cabe a TCU/CGU/MP
- **Uso interno** — alerta serve para nós decidirmos disputar/impugnar/denunciar, não para publicação

---

## Aprendizado consolidado

> Antes de partir para infra pesada (100GB dump), sempre testar se **APIs públicas resolvem o caso de uso atual**. Para milhares de CNPJs de interesse, BrasilAPI > dump. Para milhões, dump > API. Conhecer o ponto de inflexão evita engenharia desnecessária.

---

## Próximo passo concreto

Quando retomar:
1. Implementar `--pncp-licitacao ID` (Fase 2)
2. Rodar em 5-10 pregões reais recentes onde a Araticum participou
3. Avaliar se as red flags são úteis ou geram falso positivo demais
4. Decidir se vai pra Fase 3 (cache) ou pivota para outra abordagem

---

## Referências cruzadas

- [[Araticum]] — entidade principal
- [[MOC-Araticum]] — todas as notas Araticum
- [[MOC-Licitacoes]] — processos licitatórios
- [[2026-03-28-LaaS-Araticum-—-posicionamento-comercial-e-estrutura-de-planos]] — visão de produto
