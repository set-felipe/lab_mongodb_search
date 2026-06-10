import re
from bs4 import BeautifulSoup
from pydantic import BaseModel
from datetime import datetime
from decimal import Decimal

class EditalResumo(BaseModel):
    source: str = "pncp_search"
    source_record_id: str                 # numero_controle_pncp
    title: str | None = None
    description: str | None = None
    item_url: str | None = None

    orgao_cnpj: str | None = None
    orgao_nome: str | None = None
    municipio_nome: str | None = None
    uf: str | None = None

    ano: int | None = None
    numero_sequencial: int | None = None

    modalidade_nome: str | None = None
    situacao_nome: str | None = None

    data_publicacao_pncp: datetime | None = None
    data_atualizacao_pncp: datetime | None = None
    valor_global: Decimal | None = None

    captured_at: datetime
    raw_hash: str


LABEL_MAP = {
    "Id contratação PNCP": "id_contratacao_pncp",
    "Modalidade da Contratação": "modalidade",
    "Última Atualização": "ultima_atualizacao",
    "Órgão": "orgao",
    "Local": "local",
    "Objeto": "objeto",
}

ROUTE_RE = re.compile(
    r"/editais/(?P<orgao_cnpj>\d{14})/(?P<ano_compra>\d{4})/(?P<sequencial_compra>\d+)$"
)

def clean(text: str | None) -> str | None:
    if text is None:
        return None
    text = re.sub(r"\s+", " ", text).strip()
    return text or None

def parse_route(href: str | None) -> dict:
    if not href:
        return {
            "orgao_cnpj": None,
            "ano_compra": None,
            "sequencial_compra": None,
        }

    match = ROUTE_RE.search(href)
    if not match:
        return {
            "orgao_cnpj": None,
            "ano_compra": None,
            "sequencial_compra": None,
        }

    data = match.groupdict()
    data["ano_compra"] = int(data["ano_compra"])
    data["sequencial_compra"] = int(data["sequencial_compra"])
    return data

def extract_labeled_fields(card) -> dict:
    values = {}

    for strong in card.select("strong"):
        label = clean(strong.get_text(" ", strip=True))
        if not label:
            continue

        label = label.rstrip(":")
        if label not in LABEL_MAP:
            continue

        parent_text = clean(strong.parent.get_text(" ", strip=True))
        prefix = f"{label}:"

        if parent_text and parent_text.startswith(prefix):
            value = clean(parent_text[len(prefix):])
            values[LABEL_MAP[label]] = value

    return values

def split_local(local: str | None) -> tuple[str | None, str | None]:
    if not local:
        return None, None

    match = re.match(r"^(.*?)/([A-Z]{2})$", local.strip())
    if not match:
        return local, None

    municipio = clean(match.group(1))
    uf = clean(match.group(2))
    return municipio, uf

def parse_cards(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    records = []

    for card in soup.select("a.br-item[href]"):
        href_raw = clean(card.get("href"))
        route_data = parse_route(href_raw)

        # título: o primeiro strong do primeiro bloco principal
        title_node = card.select_one("div.mb-1 strong")
        titulo = clean(title_node.get_text(" ", strip=True)) if title_node else None

        labeled = extract_labeled_fields(card)
        municipio, uf = split_local(labeled.get("local"))

        source_record_id = (
            labeled.get("id_contratacao_pncp")
            or (
                f"{route_data['orgao_cnpj']}-{route_data['ano_compra']}-{route_data['sequencial_compra']}"
                if route_data["orgao_cnpj"] and route_data["ano_compra"] is not None and route_data["sequencial_compra"] is not None
                else None
            )
        )

        record = {
            "source": "pncp",
            "source_record_id": source_record_id,
            "titulo": titulo,
            "href_raw": href_raw,
            **route_data,
            **labeled,
            "municipio": municipio,
            "uf": uf,
        }

        records.append(record)

    return records