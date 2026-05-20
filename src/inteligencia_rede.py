#!/usr/bin/env python3
"""
inteligencia_rede.py

Pipeline híbrido de inteligência competitiva para licitações:
  1. Recebe lista de CNPJs (vencedores de pregão, concorrentes, etc.)
  2. Enriquece via BrasilAPI (sócios, CNAEs, endereço)
  3. Monta grafo NetworkX (CNPJ <-> sócio)
  4. Detecta red flags (sócios comuns, endereço comum, telefone comum)
  5. Exporta JSON compatível com rede-cnpj para visualização

Uso:
  python3 inteligencia_rede.py --cnpjs 62762410000127 12345678000190 ...
  python3 inteligencia_rede.py --arquivo cnpjs.txt
  python3 inteligencia_rede.py --pncp-id 12345678000100-1-000001/2024

Saídas:
  out/enriquecimento.json     -- dados brutos por CNPJ
  out/grafo.json              -- grafo no formato rede-cnpj
  out/red_flags.md            -- relatório markdown
"""

import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

try:
    import networkx as nx
except ImportError:
    sys.exit("Falta networkx: pip install networkx")


BRASILAPI_URL = "https://brasilapi.com.br/api/cnpj/v1/{cnpj}"
RATE_LIMIT_SLEEP = 1.0  # segundos entre requests (BrasilAPI ~3 req/s livre)
USER_AGENT = "Araticum-Inteligencia/0.1 (+adm@araticumcomercio.com.br)"

OUT_DIR = Path(__file__).resolve().parent.parent / "out"
OUT_DIR.mkdir(exist_ok=True)


def normaliza_cnpj(raw: str) -> str:
    return "".join(c for c in raw if c.isdigit()).zfill(14)


def consulta_brasilapi(cnpj: str, timeout: int = 15) -> dict | None:
    url = BRASILAPI_URL.format(cnpj=cnpj)
    req = Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except HTTPError as e:
        if e.code == 429:
            time.sleep(5)
            return consulta_brasilapi(cnpj, timeout)
        print(f"  ! {cnpj}: HTTP {e.code}")
        return None
    except (URLError, TimeoutError) as e:
        print(f"  ! {cnpj}: {e}")
        return None


def enriquece(cnpjs: list[str]) -> dict[str, dict]:
    resultado = {}
    for i, cnpj in enumerate(cnpjs, 1):
        print(f"[{i}/{len(cnpjs)}] {cnpj} ...", end=" ", flush=True)
        dados = consulta_brasilapi(cnpj)
        if dados:
            resultado[cnpj] = dados
            print("ok")
        else:
            print("skip")
        time.sleep(RATE_LIMIT_SLEEP)
    return resultado


def chave_socio(s: dict) -> str:
    """Identifica sócio: usa CPF parcial+nome quando PF, CNPJ quando PJ."""
    cpf_cnpj = (s.get("cnpj_cpf_do_socio") or "").strip()
    nome = (s.get("nome_socio") or "").strip().upper()
    if not cpf_cnpj and not nome:
        return ""
    return f"{cpf_cnpj}|{nome}"


def chave_endereco(d: dict) -> str:
    return "|".join(filter(None, [
        (d.get("logradouro") or "").strip().upper(),
        (d.get("numero") or "").strip(),
        (d.get("complemento") or "").strip().upper(),
        (d.get("cep") or "").strip(),
    ]))


def chave_telefone(d: dict) -> str:
    return (d.get("ddd_telefone_1") or "").strip()


def monta_grafo(enriquecimento: dict[str, dict]) -> nx.Graph:
    g = nx.Graph()
    for cnpj, d in enriquecimento.items():
        g.add_node(
            f"PJ_{cnpj}",
            tipo="PJ",
            label=d.get("razao_social", cnpj),
            cnpj=cnpj,
            uf=d.get("uf"),
            municipio=d.get("municipio"),
            porte=d.get("porte"),
            cnae=d.get("cnae_fiscal"),
        )
        for s in d.get("qsa") or []:
            k = chave_socio(s)
            if not k:
                continue
            node_id = f"PF_{k}"
            g.add_node(
                node_id,
                tipo="PF",
                label=s.get("nome_socio") or k,
                qualificacao=s.get("qualificacao_socio"),
            )
            g.add_edge(node_id, f"PJ_{cnpj}", rel=s.get("qualificacao_socio") or "socio")
    return g


def detecta_red_flags(g: nx.Graph, enriquecimento: dict) -> list[dict]:
    flags = []

    # 1. Sócio em comum entre 2+ empresas do conjunto
    for n, attrs in g.nodes(data=True):
        if attrs.get("tipo") != "PF":
            continue
        empresas = [v for v in g.neighbors(n) if v.startswith("PJ_")]
        if len(empresas) >= 2:
            flags.append({
                "tipo": "socio_comum",
                "severidade": "alta" if len(empresas) >= 3 else "media",
                "socio": attrs.get("label"),
                "empresas": [g.nodes[e]["cnpj"] for e in empresas],
                "descricao": f"{attrs.get('label')} é sócio de {len(empresas)} empresas do conjunto",
            })

    # 2. Endereço em comum
    enderecos = defaultdict(list)
    for cnpj, d in enriquecimento.items():
        k = chave_endereco(d)
        if k:
            enderecos[k].append(cnpj)
    for k, cnpjs in enderecos.items():
        if len(cnpjs) >= 2:
            flags.append({
                "tipo": "endereco_comum",
                "severidade": "alta",
                "endereco": k.replace("|", " "),
                "empresas": cnpjs,
                "descricao": f"{len(cnpjs)} empresas no mesmo endereço",
            })

    # 3. Telefone em comum
    telefones = defaultdict(list)
    for cnpj, d in enriquecimento.items():
        k = chave_telefone(d)
        if k and len(k) >= 10:
            telefones[k].append(cnpj)
    for k, cnpjs in telefones.items():
        if len(cnpjs) >= 2:
            flags.append({
                "tipo": "telefone_comum",
                "severidade": "alta",
                "telefone": k,
                "empresas": cnpjs,
                "descricao": f"{len(cnpjs)} empresas com mesmo telefone",
            })

    return flags


def exporta_rede_cnpj(g: nx.Graph, out: Path) -> None:
    """JSON no formato esperado pelo rede-cnpj (importação manual)."""
    nodes = []
    for n, attrs in g.nodes(data=True):
        nodes.append({
            "id": n,
            "descricao": attrs.get("label", n),
            "tipo": "PJ" if attrs.get("tipo") == "PJ" else "PF",
            "cor": "#ff6b6b" if attrs.get("tipo") == "PJ" else "#4ecdc4",
            **{k: v for k, v in attrs.items() if k != "label"},
        })
    edges = [
        {"source": u, "target": v, "descricao": d.get("rel", "")}
        for u, v, d in g.edges(data=True)
    ]
    out.write_text(json.dumps({"no": nodes, "ligacao": edges}, indent=2, ensure_ascii=False))


def relatorio_markdown(flags: list[dict], enriquecimento: dict, out: Path) -> None:
    lines = [
        "# Relatório de Inteligência Competitiva\n",
        f"**CNPJs analisados:** {len(enriquecimento)}",
        f"**Red flags detectadas:** {len(flags)}\n",
        "## Empresas\n",
        "| CNPJ | Razão Social | Porte | UF | Sócios |",
        "|---|---|---|---|---|",
    ]
    for cnpj, d in enriquecimento.items():
        socios = ", ".join(s.get("nome_socio", "") for s in (d.get("qsa") or []))
        lines.append(f"| {cnpj} | {d.get('razao_social','')} | {d.get('porte','')} | {d.get('uf','')} | {socios} |")

    lines.append("\n## Red Flags\n")
    if not flags:
        lines.append("_Nenhum vínculo suspeito detectado entre as empresas analisadas._")
    else:
        por_sev = defaultdict(list)
        for f in flags:
            por_sev[f["severidade"]].append(f)
        for sev in ("alta", "media", "baixa"):
            if not por_sev[sev]:
                continue
            lines.append(f"\n### Severidade {sev.upper()}\n")
            for f in por_sev[sev]:
                lines.append(f"- **{f['tipo']}** — {f['descricao']}")
                lines.append(f"  - CNPJs: {', '.join(f['empresas'])}")
    out.write_text("\n".join(lines))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cnpjs", nargs="+", help="lista de CNPJs (com ou sem formatação)")
    ap.add_argument("--arquivo", help="arquivo .txt com 1 CNPJ por linha")
    ap.add_argument("--out", default=str(OUT_DIR), help=f"diretório de saída (default: {OUT_DIR})")
    args = ap.parse_args()

    cnpjs = []
    if args.cnpjs:
        cnpjs.extend(args.cnpjs)
    if args.arquivo:
        cnpjs.extend(Path(args.arquivo).read_text().splitlines())
    cnpjs = sorted({normaliza_cnpj(c) for c in cnpjs if c.strip()})
    if not cnpjs:
        ap.error("forneça --cnpjs ou --arquivo")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    print(f"\n>> Enriquecendo {len(cnpjs)} CNPJs via BrasilAPI...\n")
    enriquecimento = enriquece(cnpjs)
    (out / "enriquecimento.json").write_text(json.dumps(enriquecimento, indent=2, ensure_ascii=False))

    print(f"\n>> Montando grafo e detectando red flags...")
    g = monta_grafo(enriquecimento)
    flags = detecta_red_flags(g, enriquecimento)
    exporta_rede_cnpj(g, out / "grafo.json")
    relatorio_markdown(flags, enriquecimento, out / "red_flags.md")

    print(f"\n>> Resultado:")
    print(f"   nós:     {g.number_of_nodes()}")
    print(f"   arestas: {g.number_of_edges()}")
    print(f"   flags:   {len(flags)}")
    print(f"\nSaídas em: {out}/")
    print(f"  - enriquecimento.json")
    print(f"  - grafo.json (importar em rede-cnpj)")
    print(f"  - red_flags.md")


if __name__ == "__main__":
    main()
