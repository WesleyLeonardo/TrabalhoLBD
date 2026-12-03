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
DEFAULT_CACHE_DIR = Path("./carga/cache_cartola")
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
def carregar_atletas_mercado(
    cur: psycopg2.extensions.cursor,
    atletas_list: list[dict[str, Any]],
) -> dict[int, Decimal]:
    sql = """
        INSERT INTO trabalholbd.atleta (
            id_atleta, nome_completo, apelido, preco_atual,
            id_posicao, id_situacao, id_clube_atual
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (id_atleta) DO UPDATE
           SET nome_completo  = EXCLUDED.nome_completo,
               apelido        = EXCLUDED.apelido,
               id_posicao     = EXCLUDED.id_posicao,
               id_situacao    = EXCLUDED.id_situacao,
               id_clube_atual = EXCLUDED.id_clube_atual;
    """
    precos_iniciais: dict[int, Decimal] = {}
    for atl in atletas_list:
        atleta_id = int(atl["atleta_id"])
        apelido = (atl.get("apelido") or f"Atleta {atleta_id}").strip()
        nome_completo = (atl.get("nome") or apelido).strip()
        preco = normalizar_preco(atl.get("preco_num"))
        pos_id = int(atl["posicao_id"])
        sit_id = int(atl["status_id"])
        clube_id = atl.get("clube_id")
        clube_id = int(clube_id) if clube_id and int(clube_id) > 0 else None

        cur.execute(
            sql,
            (atleta_id, nome_completo, apelido, preco, pos_id, sit_id, clube_id),
        )
        precos_iniciais[atleta_id] = preco
    return precos_iniciais


def obter_scouts_permitidos(cur: psycopg2.extensions.cursor) -> set[tuple[str, int]]:
    cur.execute(
        """
        SELECT sigla_scout, id_posicao
          FROM trabalholbd.scout_posicao;
        """
    )
    permitidos = {(row[0], int(row[1])) for row in cur.fetchall()}
    if not permitidos:
        raise RuntimeError(
            "Tabela tipo_scout/scout_posicao vazia. Execute 02-dados.sql antes de CargaDados.py."
        )
    return permitidos


def carregar_rodada_e_partidas(
    cur: psycopg2.extensions.cursor,
    num_rodada: int,
    partidas_payload: dict[str, Any],
) -> dict[int, tuple[int, bool]]:
    if partidas_payload.get("clubes"):
        carregar_clubes(cur, partidas_payload["clubes"])

    cur.execute(
        """
        INSERT INTO trabalholbd.rodada (numero, estado)
        VALUES (%s, %s)
        ON CONFLICT (numero) DO NOTHING;
        """,
        (num_rodada, "fechada"),
    )

    sql_partida = """
        INSERT INTO trabalholbd.partida (
            id_partida, local, data, hora,
            placar_mandante, placar_visitante, valida,
            num_rodada, id_clube_mandante, id_clube_visitante
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (id_partida) DO UPDATE
           SET local              = EXCLUDED.local,
               data               = EXCLUDED.data,
               hora               = EXCLUDED.hora,
               placar_mandante    = EXCLUDED.placar_mandante,
               placar_visitante   = EXCLUDED.placar_visitante,
               valida             = EXCLUDED.valida,
               num_rodada         = EXCLUDED.num_rodada,
               id_clube_mandante  = EXCLUDED.id_clube_mandante,
               id_clube_visitante = EXCLUDED.id_clube_visitante;
    """

    mapa_clube_partida: dict[int, tuple[int, bool]] = {}
    for p in partidas_payload.get("partidas") or []:
        partida_id = int(p["partida_id"])
        mandante_id = int(p["clube_casa_id"])
        visitante_id = int(p["clube_visitante_id"])
        if mandante_id == visitante_id:
            continue

        local = (p.get("local") or "A definir").strip() or "A definir"
        data_p, hora_p = parse_data_hora_partida(p.get("partida_data"))

        placar_m = p.get("placar_oficial_mandante")
        placar_v = p.get("placar_oficial_visitante")
        if placar_m is None or placar_v is None:
            placar_m, placar_v = None, None
        else:
            placar_m, placar_v = int(placar_m), int(placar_v)

        valida = bool(p.get("valida", True))

        cur.execute(
            sql_partida,
            (
                partida_id, local, data_p, hora_p,
                placar_m, placar_v, valida,
                num_rodada, mandante_id, visitante_id,
            ),
        )
        mapa_clube_partida[mandante_id] = (partida_id, valida)
        mapa_clube_partida[visitante_id] = (partida_id, valida)

    return mapa_clube_partida


def carregar_pontuados_rodada(
    cur: psycopg2.extensions.cursor,
    num_rodada: int,
    pontuados_payload: dict[str, Any],
    mapa_clube_partida: dict[int, tuple[int, bool]],
    precos_iniciais: dict[int, Decimal],
    id_situacao_nulo: int,
    scouts_permitidos: set[tuple[str, int]],
) -> None:
    if pontuados_payload.get("clubes"):
        carregar_clubes(cur, pontuados_payload["clubes"])

    sql_atleta_ausente = """
        INSERT INTO trabalholbd.atleta (
            id_atleta, nome_completo, apelido, preco_atual,
            id_posicao, id_situacao, id_clube_atual
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (id_atleta) DO NOTHING;
    """

    sql_atleta_rodada = """
        INSERT INTO trabalholbd.atleta_rodada (
            id_atleta, num_rodada, id_clube, preco, entrou_em_campo
        )
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (id_atleta, num_rodada) DO UPDATE
           SET id_clube        = EXCLUDED.id_clube,
               entrou_em_campo = EXCLUDED.entrou_em_campo;
    """

    sql_scout = """
        INSERT INTO trabalholbd.estatistica_scout (
            id_atleta, id_partida, sigla_scout, quantidade
        )
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (id_atleta, id_partida, sigla_scout) DO UPDATE
           SET quantidade = EXCLUDED.quantidade;
    """

    atletas_dict = pontuados_payload.get("atletas") or {}
    for chave_id, info in atletas_dict.items():
        atleta_id = int(chave_id)
        clube_id = info.get("clube_id")
        posicao_id = info.get("posicao_id")
        if not clube_id or not posicao_id:
            continue

        clube_id = int(clube_id)
        posicao_id = int(posicao_id)
        apelido = (info.get("apelido") or f"Atleta {atleta_id}").strip()
        entrou = bool(info.get("entrou_em_campo", False))
        preco = precos_iniciais.get(atleta_id, Decimal("1.00"))

        cur.execute(
            sql_atleta_ausente,
            (atleta_id, apelido, apelido, preco, posicao_id, id_situacao_nulo, None),
        )

        cur.execute(
            sql_atleta_rodada,
            (atleta_id, num_rodada, clube_id, preco, entrou),
        )

        partida_info = mapa_clube_partida.get(clube_id)
        if not entrou or partida_info is None:
            continue

        id_partida, partida_valida = partida_info
        if not partida_valida:
            continue

        scouts = info.get("scout") or {}
        for sigla_raw, qtd_raw in scouts.items():
            sigla = str(sigla_raw).strip().upper()
            qtd = int(qtd_raw or 0)
            if qtd <= 0:
                continue
            if (sigla, posicao_id) not in scouts_permitidos:
                continue
            cur.execute(sql_scout, (atleta_id, id_partida, sigla, qtd))


def determinar_rodadas(
    status_mercado: dict[str, Any],
    inicio_arg: int | None,
    fim_arg: int | None,
) -> list[int]:
    rodada_atual = int(status_mercado.get("rodada_atual") or 11)
    status = int(status_mercado.get("status_mercado") or 1)
    ultima_jogada = 38 if (rodada_atual == 38 and status != 1) else max(1, rodada_atual - 1)

    inicio = inicio_arg if inicio_arg is not None else 1
    fim = fim_arg if fim_arg is not None else min(ultima_jogada, max(30, inicio + 29))

    if inicio < 1 or fim > 38 or inicio > fim:
        raise ValueError(f"Intervalo de rodadas inválido: {inicio}..{fim}")
    if (fim - inicio + 1) < 10:
        raise ValueError("Devem ser carregadas pelo menos 10 rodadas já jogadas.")
    return list(range(inicio, fim + 1))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Carga idempotente da API do Cartola para a Liga FACOM Fantasy."
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=DEFAULT_CACHE_DIR,
        help="Diretório para salvar/ler os arquivos JSON da API (padrão: ./carga/cache_cartola).",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Ignora o cache local e baixa novamente os dados da API.",
    )
    parser.add_argument("--rodada-inicio", type=int, default=None, help="Rodada inicial (1..38).")
    parser.add_argument("--rodada-fim", type=int, default=None, help="Rodada final (1..38).")
    args = parser.parse_args()

    client = CartolaClient(cache_dir=args.cache_dir, refresh=args.refresh)

    status_mercado = client.get_json("/mercado/status", "mercado_status.json")
    mercado = client.get_json("/atletas/mercado", "atletas_mercado.json")
    esquemas = client.get_json("/esquemas", "esquemas.json")
    rodadas = determinar_rodadas(status_mercado, args.rodada_inicio, args.rodada_fim)

    logger.info("Carregando rodadas já jogadas: %s", rodadas)

    dados_rodadas: dict[int, tuple[dict[str, Any], dict[str, Any]]] = {}
    for num_rodada in rodadas:
        partidas_json = client.get_json(
            f"/partidas/{num_rodada}",
            f"partidas_r{num_rodada:02d}.json",
        )
        pontuados_json = client.get_json(
            f"/atletas/pontuados/{num_rodada}",
            f"pontuados_r{num_rodada:02d}.json",
        )
        dados_rodadas[num_rodada] = (partidas_json, pontuados_json)

    conn = conectar_banco()
    try:
        with conn:
            with conn.cursor() as cur:
                logger.info("Inserindo/atualizando clubes, posições, situações e esquemas...")
                carregar_clubes(cur, mercado.get("clubes") or {})
                mapa_posicoes = carregar_posicoes(cur, mercado.get("posicoes") or {})
                id_situacao_nulo = carregar_situacoes(cur, mercado.get("status") or {})
                sincronizar_scout_posicao(cur)
                scouts_permitidos = obter_scouts_permitidos(cur)
                carregar_esquemas(cur, esquemas, mapa_posicoes)

                logger.info("Inserindo/atualizando atletas do mercado...")
                precos_iniciais = carregar_atletas_mercado(cur, mercado.get("atletas") or [])

                for num_rodada in rodadas:
                    partidas_json, pontuados_json = dados_rodadas[num_rodada]
                    logger.info("Processando rodada %02d (partidas e scouts)...", num_rodada)
                    mapa_clube_partida = carregar_rodada_e_partidas(cur, num_rodada, partidas_json)
                    carregar_pontuados_rodada(
                        cur=cur,
                        num_rodada=num_rodada,
                        pontuados_payload=pontuados_json,
                        mapa_clube_partida=mapa_clube_partida,
                        precos_iniciais=precos_iniciais,
                        id_situacao_nulo=id_situacao_nulo,
                        scouts_permitidos=scouts_permitidos,
                    )

        logger.info("Carga finalizada com sucesso (%d rodadas processadas).", len(rodadas))
    finally:
        conn.close()


if __name__ == "__main__":
    main()