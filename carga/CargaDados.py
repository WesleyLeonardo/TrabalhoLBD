from __future__ import annotations
import argparse
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
import json
import logging
import os
from pathlib import Path
import time
import unicodedata
from typing import Any
import psycopg2
import requests

API_BASE_URL = "https://api.cartola.globo.com"
DEFAULT_CACHE_DIR = Path("cache_cartola")
RATE_LIMIT_SECONDS = 1.0

HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
}

POSICOES_VALIDAS = {"gol", "lat", "zag", "mei", "ata", "tec"}
SITUACOES_VALIDAS = {"provável", "dúvida", "suspenso", "contundido", "nulo"}
ESQUEMAS_VALIDOS = {"3-4-3", "3-5-2", "4-3-3", "4-4-2", "4-5-1", "5-3-2", "5-4-1"}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("carga_facom_fantasy")


class CartolaClient:

    def __init__(self, cache_dir: Path, refresh: bool = False) -> None:
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.refresh = refresh
        self.session = requests.Session()
        self.session.headers.update(HTTP_HEADERS)
        self._last_request_ts: float = 0.0

    def _respect_rate_limit(self) -> None:
        elapsed = time.monotonic() - self._last_request_ts
        if self._last_request_ts > 0 and elapsed < RATE_LIMIT_SECONDS:
            time.sleep(RATE_LIMIT_SECONDS - elapsed)

    def get_json(self, endpoint: str, cache_filename: str) -> Any:
        cache_path = self.cache_dir / cache_filename

        if cache_path.exists() and not self.refresh:
            logger.info("Lendo cache local: %s", cache_path)
            with cache_path.open("r", encoding="utf-8") as fp:
                return json.load(fp)

        url = f"{API_BASE_URL}{endpoint}"
        self._respect_rate_limit()
        logger.info("Consultando API: %s", url)
        response = self.session.get(url, timeout=30)
        self._last_request_ts = time.monotonic()
        response.raise_for_status()
        payload = response.json()

        with cache_path.open("w", encoding="utf-8") as fp:
            json.dump(payload, fp, ensure_ascii=False, indent=2)
        logger.info("Cache salvo em: %s", cache_path)
        return payload


def normalizar_abreviacao_clube(raw: str | None, clube_id: int) -> str:
    texto = (raw or "").strip()
    sem_acento = "".join(
        ch for ch in unicodedata.normalize("NFKD", texto)
        if not unicodedata.combining(ch)
    )
    letras = "".join(ch for ch in sem_acento.upper() if "A" <= ch <= "Z")
    if len(letras) >= 3:
        return letras[:3]
    return f"{letras}{'X' * (3 - len(letras))}"[:3]


def normalizar_preco(valor: Any) -> Decimal:
    try:
        dec = Decimal(str(valor if valor is not None else "1.00"))
    except Exception:
        dec = Decimal("1.00")
    if dec < Decimal("1.00"):
        dec = Decimal("1.00")
    return dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def extrair_url_escudo(clube: dict[str, Any]) -> str:
    escudos = clube.get("escudos") or {}
    for chave in ("60x60", "45x45", "30x30"):
        if escudos.get(chave):
            return str(escudos[chave]).strip()
    return "https://s.sde.globo.com/media/organizations/default.png"


def parse_data_hora_partida(raw: str | None) -> tuple[Any, Any]:
    if raw:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
            try:
                dt = datetime.strptime(raw.strip(), fmt)
                return dt.date(), dt.time()
            except ValueError:
                continue
    fallback = datetime(2026, 1, 1, 0, 0, 0)
    return fallback.date(), fallback.time()


def conectar_banco() -> psycopg2.extensions.connection:
    return psycopg2.connect(
        host=os.getenv("PGHOST", "localhost"),
        port=int(os.getenv("PGPORT", "5432")),
        dbname=os.getenv("PGDATABASE", "lbd"),
        user=os.getenv("PGUSER", "lbd"),
        password=os.getenv("PGPASSWORD", "lbd"),
    )


def carregar_clubes(cur: psycopg2.extensions.cursor, clubes_dict: dict[str, Any]) -> None:
    sql = """
        INSERT INTO trabalholbd.clube (id_clube, nome, abreviacao, url_escudo)
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (id_clube) DO UPDATE
           SET nome       = EXCLUDED.nome,
               abreviacao = EXCLUDED.abreviacao,
               url_escudo = EXCLUDED.url_escudo;
    """
    for chave, clube in clubes_dict.items():
        clube_id = int(clube.get("id") or chave)
        if clube_id <= 0:
            continue
        nome = (clube.get("nome") or clube.get("nome_fantasia") or f"Clube {clube_id}").strip()
        abrev = normalizar_abreviacao_clube(clube.get("abreviacao"), clube_id)
        escudo = extrair_url_escudo(clube)
        cur.execute(sql, (clube_id, nome, abrev, escudo))


def carregar_posicoes(cur: psycopg2.extensions.cursor, posicoes_dict: dict[str, Any]) -> dict[str, int]:
    sql = """
        INSERT INTO trabalholbd.posicao (id_posicao, nome, abreviacao)
        VALUES (%s, %s, %s)
        ON CONFLICT (id_posicao) DO UPDATE
           SET nome       = EXCLUDED.nome,
               abreviacao = EXCLUDED.abreviacao;
    """
    mapa_abrev_id: dict[str, int] = {}
    for chave, pos in posicoes_dict.items():
        pos_id = int(pos.get("id") or chave)
        abrev = (pos.get("abreviacao") or "").strip().lower()
        nome = (pos.get("nome") or abrev).strip()
        if pos_id <= 0 or abrev not in POSICOES_VALIDAS:
            continue
        cur.execute(sql, (pos_id, nome, abrev))
        mapa_abrev_id[abrev] = pos_id
    return mapa_abrev_id


def carregar_situacoes(cur: psycopg2.extensions.cursor, status_dict: dict[str, Any]) -> int:
    sql = """
        INSERT INTO trabalholbd.situacao (id_situacao, nome)
        VALUES (%s, %s)
        ON CONFLICT (id_situacao) DO UPDATE
           SET nome = EXCLUDED.nome;
    """
    id_situacao_nulo = 6
    for chave, st in status_dict.items():
        st_id = int(st.get("id") or chave)
        nome = (st.get("nome") or "").strip()
        if st_id <= 0 or nome.lower() not in SITUACOES_VALIDAS:
            continue
        cur.execute(sql, (st_id, nome))
        if nome.lower() == "nulo":
            id_situacao_nulo = st_id
    return id_situacao_nulo


def sincronizar_scout_posicao(cur: psycopg2.extensions.cursor) -> None:
    sql = """
        INSERT INTO trabalholbd.scout_posicao (sigla_scout, id_posicao)
        SELECT ts.sigla, p.id_posicao
          FROM trabalholbd.tipo_scout ts
          JOIN trabalholbd.posicao p
            ON (
                 (ts.sigla IN ('DE', 'DP', 'GS') AND p.abreviacao = 'gol')
              OR (ts.sigla = 'SG' AND p.abreviacao IN ('gol', 'lat', 'zag'))
              OR (ts.sigla NOT IN ('DE', 'DP', 'GS', 'SG')
                  AND p.abreviacao IN ('gol', 'lat', 'zag', 'mei', 'ata'))
            )
        ON CONFLICT (sigla_scout, id_posicao) DO NOTHING;
    """
    cur.execute(sql)


def carregar_esquemas(
    cur: psycopg2.extensions.cursor,
    esquemas_list: list[dict[str, Any]],
    mapa_posicoes: dict[str, int],
) -> None:
    sql_esquema = """
        INSERT INTO trabalholbd.esquema_tatico (id_esquema, nome)
        VALUES (%s, %s)
        ON CONFLICT (id_esquema) DO UPDATE
           SET nome = EXCLUDED.nome;
    """
    sql_esq_pos = """
        INSERT INTO trabalholbd.esquema_posicao (id_esquema, id_posicao, quantidade)
        VALUES (%s, %s, %s)
        ON CONFLICT (id_esquema, id_posicao) DO UPDATE
           SET quantidade = EXCLUDED.quantidade;
    """
    for esq in esquemas_list:
        esq_id = int(esq["esquema_id"])
        nome = str(esq["nome"]).strip()
        if nome not in ESQUEMAS_VALIDOS:
            continue
        cur.execute(sql_esquema, (esq_id, nome))
        for abrev, qtd in (esq.get("posicoes") or {}).items():
            pos_id = mapa_posicoes.get(abrev.strip().lower())
            if pos_id is not None:
                cur.execute(sql_esq_pos, (esq_id, pos_id, int(qtd)))