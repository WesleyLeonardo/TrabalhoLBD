from __future__ import annotations
from decimal import Decimal, InvalidOperation
import os
import sys
from typing import Any, Sequence
import psycopg2
from psycopg2 import errors


MENSAGENS_CONSTRAINTS = {
    "uq_tecnico_email": "Já existe um técnico cadastrado com este e-mail.",
    "ck_tecnico_email": "O formato do e-mail informado é inválido.",
    "uq_liga_codigo": "Já existe uma liga usando este código de convite.",
    "ck_liga_limite": "O limite de participantes da liga deve ser maior que zero.",
    "uq_rodada_unica_aberta": "Já existe outra rodada aberta; apenas uma rodada pode ficar aberta por vez.",
    "ck_rodada_numero": "O número da rodada deve estar entre 1 e 38.",
    "pk_escalacao_atleta": "Este atleta já está incluído nesta escalação.",
    "uq_escalacao_unico_capitao": "A escalação já possui um capitão definido.",
    "fk_escalacao_esquema": "Esquema tático informado não existe.",
    "fk_escalacao_rodada": "A rodada informada não existe.",
    "fk_esc_atleta_escalacao": "Crie/escolha primeiro o esquema tático da escalação para esta rodada.",
}


def conectar_banco() -> psycopg2.extensions.connection:
    conn = psycopg2.connect(
        host=os.getenv("PGHOST", "localhost"),
        port=int(os.getenv("PGPORT", "5432")),
        dbname=os.getenv("PGDATABASE", "lbd"),
        user=os.getenv("PGUSER", "lbd"),
        password=os.getenv("PGPASSWORD", "lbd"),
    )
    with conn.cursor() as cur:
        cur.execute("SET search_path TO trabalholbd, public;")
    conn.commit()
    return conn


def tratar_erro_banco(conn: psycopg2.extensions.connection, err: psycopg2.Error) -> None:
    conn.rollback()
    diag = getattr(err, "diag", None)
    constraint = getattr(diag, "constraint_name", None) if diag else None
    primaria = getattr(diag, "message_primary", None) if diag else None
    detalhe = getattr(diag, "message_detail", None) if diag else None

    print("\n[OPERAÇÃO RECUSADA PELO BANCO DE DADOS]")
    if isinstance(err, errors.RaiseException) and primaria:
        print(f"Motivo: {primaria}")
    elif constraint and constraint in MENSAGENS_CONSTRAINTS:
        print(f"Motivo: {MENSAGENS_CONSTRAINTS[constraint]}")
        if primaria:
            print(f"Detalhe técnico ({constraint}): {primaria}")
    else:
        print(f"Motivo: {primaria or str(err).strip()}")
        if detalhe:
            print(f"Detalhe: {detalhe}")


def formatar_valor(valor: Any) -> str:
    if valor is None:
        return "-"
    if isinstance(valor, bool):
        return "Sim" if valor else "Não"
    if isinstance(valor, Decimal):
        return f"{valor:.2f}"
    return str(valor)


def imprimir_tabela(cabecalhos: Sequence[str], linhas: Sequence[Sequence[Any]]) -> None:
    if not linhas:
        print("\n(Nenhum registro encontrado.)")
        return

    matriz = [[formatar_valor(cel) for cel in linha] for linha in linhas]
    larguras = [len(str(h)) for h in cabecalhos]
    for linha in matriz:
        for idx, cel in enumerate(linha):
            larguras[idx] = max(larguras[idx], len(cel))

    separador = "+-" + "-+-".join("-" * w for w in larguras) + "-+"
    cabecalho_fmt = "| " + " | ".join(
        str(h).ljust(larguras[idx]) for idx, h in enumerate(cabecalhos)
    ) + " |"

    print(f"\n{separador}")
    print(cabecalho_fmt)
    print(separador)
    for linha in matriz:
        print(
            "| "
            + " | ".join(cel.ljust(larguras[idx]) for idx, cel in enumerate(linha))
            + " |"
        )
    print(separador)


def ler_texto(prompt: str, obrigatorio: bool = True) -> str | None:
    while True:
        valor = input(prompt).strip()
        if valor:
            return valor
        if not obrigatorio:
            return None
        print("Entrada vazia. Informe um valor.")


def ler_inteiro(prompt: str, padrao: int | None = None) -> int | None:
    while True:
        sufixo = f" [{padrao}]" if padrao is not None else ""
        bruto = input(f"{prompt}{sufixo}: ").strip()
        if not bruto:
            return padrao
        try:
            return int(bruto)
        except ValueError:
            print("Valor inválido. Digite um número inteiro.")


def ler_decimal_opcional(prompt: str) -> Decimal | None:
    while True:
        bruto = input(prompt).strip().replace(",", ".")
        if not bruto:
            return None
        try:
            return Decimal(bruto)
        except InvalidOperation:
            print("Valor inválido. Informe um número (ex.: 12.50) ou deixe em branco.")


def ler_booleano(prompt: str, padrao: bool = True) -> bool:
    dica = "S/n" if padrao else "s/N"
    while True:
        bruto = input(f"{prompt} ({dica}): ").strip().lower()
        if not bruto:
            return padrao
        if bruto in ("s", "sim", "y", "yes"):
            return True
        if bruto in ("n", "nao", "não", "no"):
            return False
        print("Responda com 's' ou 'n'.")


class Trabalho:
    def __init__(self, conn: psycopg2.extensions.connection) -> None:
        self.conn = conn
        self.id_tecnico_ativo: int | None = None

    def obter_tecnico_ativo(self) -> tuple[int, str, str, Decimal] | None:
        if self.id_tecnico_ativo is None:
            return None
        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT id_tecnico, apelido, nome_time, patrimonio
                  FROM tecnico
                 WHERE id_tecnico = %s;
                """,
                (self.id_tecnico_ativo,),
            )
            row = cur.fetchone()
        if row is None:
            self.id_tecnico_ativo = None
        return row

    def obter_rodada_aberta(self) -> int | None:
        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT numero
                  FROM rodada
                 WHERE estado = %s
                 LIMIT 1;
                """,
                ("aberta",),
            )
            row = cur.fetchone()
        return int(row[0]) if row else None

    def exigir_tecnico_ativo(self) -> int | None:
        if self.id_tecnico_ativo is None:
            print("\nNenhum técnico selecionado. Selecione ou cadastre um técnico em [1] Perfil e Ligas.")
            return None
        return self.id_tecnico_ativo

    def informar_rodada_alvo(self) -> int | None:
        rodada_aberta = self.obter_rodada_aberta()
        num = ler_inteiro("Número da rodada", padrao=rodada_aberta)
        if num is None:
            print("Informe o número de uma rodada.")
        return num

    def menu_perfil_e_ligas(self) -> None:
        while True:
            print("\n--- PERFIL E LIGAS ---")
            print("1. Cadastrar novo técnico")
            print("2. Selecionar técnico ativo na sessão")
            print("3. Listar ligas disponíveis")
            print("4. Criar nova liga")
            print("5. Entrar em uma liga")
            print("0. Voltar")
            op = input("Opção: ").strip()

            if op == "1":
                self.cadastrar_tecnico()
            elif op == "2":
                self.selecionar_tecnico()
            elif op == "3":
                self.listar_ligas()
            elif op == "4":
                self.criar_liga()
            elif op == "5":
                self.entrar_em_liga()
            elif op == "0":
                return
            else:
                print("Opção inválida.")

    def cadastrar_tecnico(self) -> None:
        print("\n[Cadastro de Técnico]")
        nome = ler_texto("Nome completo: ")
        email = ler_texto("E-mail: ")
        apelido = ler_texto("Apelido de exibição: ")
        nome_time = ler_texto("Nome do time: ")

        try:
            with self.conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO tecnico (nome, email, apelido, nome_time)
                    VALUES (%s, %s, %s, %s)
                    RETURNING id_tecnico, apelido, nome_time, patrimonio;
                    """,
                    (nome, email, apelido, nome_time),
                )
                novo = cur.fetchone()
            self.conn.commit()
            self.id_tecnico_ativo = int(novo[0])
            print(
                f"\nTécnico cadastrado e selecionado na sessão: "
                f"ID {novo[0]} | {novo[1]} ({novo[2]}) | Patrimônio: C$ {novo[3]:.2f}"
            )
        except psycopg2.Error as err:
            tratar_erro_banco(self.conn, err)

    def selecionar_tecnico(self) -> None:
        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT id_tecnico, apelido, nome_time, email, patrimonio
                  FROM tecnico
                 ORDER BY id_tecnico;
                """
            )
            tecnicos = cur.fetchall()

        imprimir_tabela(
            ["ID", "Apelido", "Time", "E-mail", "Patrimônio (C$)"],
            tecnicos,
        )
        if not tecnicos:
            return

        id_escolhido = ler_inteiro("Digite o ID do técnico para ativar na sessão")
        if id_escolhido is None:
            return

        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT id_tecnico, apelido, nome_time
                  FROM tecnico
                 WHERE id_tecnico = %s;
                """,
                (id_escolhido,),
            )
            row = cur.fetchone()

        if row is None:
            print(f"Técnico com ID {id_escolhido} não encontrado.")
            return

        self.id_tecnico_ativo = int(row[0])
        print(f"Técnico ativo definido: {row[1]} ({row[2]}).")

    def listar_ligas(self) -> None:
        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT l.id_liga,
                       l.nome,
                       CASE WHEN l.publica THEN 'Pública' ELSE 'Privada' END AS acesso,
                       COUNT(lp.id_tecnico) || '/' || l.limite_participantes AS vagas,
                       d.apelido AS dono,
                       COALESCE(l.descricao, '-') AS descricao
                  FROM liga l
                  JOIN tecnico d ON d.id_tecnico = l.id_dono
                  LEFT JOIN liga_participacao lp ON lp.id_liga = l.id_liga
                 GROUP BY l.id_liga, l.nome, l.publica, l.limite_participantes, d.apelido, l.descricao
                 ORDER BY l.id_liga;
                """
            )
            ligas = cur.fetchall()

        imprimir_tabela(
            ["ID", "Liga", "Acesso", "Participantes", "Dono", "Descrição"],
            ligas,
        )

    def criar_liga(self) -> None:
        id_tecnico = self.exigir_tecnico_ativo()
        if id_tecnico is None:
            return

        print("\n[Criar Nova Liga]")
        nome = ler_texto("Nome da liga: ")
        descricao = ler_texto("Descrição (opcional): ", obrigatorio=False)
        codigo_convite = ler_texto("Código de convite único: ")
        limite = ler_inteiro("Limite máximo de participantes")
        publica = ler_booleano("A liga será pública?", padrao=True)

        if limite is None:
            print("Limite inválido.")
            return

        try:
            with self.conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO liga (
                        nome, descricao, codigo_convite,
                        limite_participantes, publica, id_dono
                    )
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING id_liga, nome;
                    """,
                    (nome, descricao, codigo_convite, limite, publica, id_tecnico),
                )
                id_liga, nome_liga = cur.fetchone()

                cur.execute(
                    """
                    INSERT INTO liga_participacao (id_tecnico, id_liga)
                    VALUES (%s, %s);
                    """,
                    (id_tecnico, id_liga),
                )
            self.conn.commit()
            print(f'\nLiga "{nome_liga}" (ID {id_liga}) criada com sucesso. Você já foi inscrito como dono.')
        except psycopg2.Error as err:
            tratar_erro_banco(self.conn, err)

    def entrar_em_liga(self) -> None:
        id_tecnico = self.exigir_tecnico_ativo()
        if id_tecnico is None:
            return

        self.listar_ligas()
        id_liga = ler_inteiro("ID da liga desejada")
        if id_liga is None:
            return

        codigo = ler_texto(
            "Código de convite (deixe em branco se for pública): ",
            obrigatorio=False,
        )

        try:
            with self.conn.cursor() as cur:
                cur.execute(
                    "CALL sp_entrar_liga(%s, %s, %s);",
                    (id_tecnico, id_liga, codigo),
                )
            self.conn.commit()
            print("\nEntrada na liga registrada com sucesso!")
        except psycopg2.Error as err:
            tratar_erro_banco(self.conn, err)

    def menu_mercado_e_escalacao(self) -> None:
        while True:
            print("\n--- MERCADO E ESCALAÇÃO ---")
            print("1. Consultar mercado da rodada aberta (com filtros)")
            print("2. Ver minha escalação")
            print("3. Escolher / alterar esquema tático da escalação")
            print("4. Incluir atleta na escalação")
            print("5. Remover atleta da escalação")
            print("6. Definir capitão da escalação")
            print("7. Confirmar escalação")
            print("0. Voltar")
            op = input("Opção: ").strip()

            if op == "1":
                self.consultar_mercado()
            elif op == "2":
                self.ver_escalacao()
            elif op == "3":
                self.definir_esquema()
            elif op == "4":
                self.incluir_atleta()
            elif op == "5":
                self.remover_atleta()
            elif op == "6":
                self.definir_capitao()
            elif op == "7":
                self.confirmar_escalacao()
            elif op == "0":
                return
            else:
                print("Opção inválida.")

    def consultar_mercado(self) -> None:
        print("\n[Mercado da Rodada Aberta — deixe em branco para não filtrar]")
        pos_filtro = ler_texto("Posição (gol, lat, zag, mei, ata, tec): ", obrigatorio=False)
        clube_filtro = ler_texto("Clube (sigla de 3 letras ou parte do nome): ", obrigatorio=False)
        preco_max = ler_decimal_opcional("Preço máximo em C$ (ex.: 12.00): ")
        limite = ler_inteiro("Quantidade máxima de linhas a exibir", padrao=30) or 30

        clube_like = f"%{clube_filtro}%" if clube_filtro else None

        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT rodada_aberta,
                       id_atleta,
                       apelido,
                       clube_abreviacao || ' - ' || clube AS clube,
                       posicao_abreviacao AS pos,
                       situacao,
                       preco_atual,
                       media,
                       pontuacao_ultima_rodada
                  FROM vw_mercado
                 WHERE (%s IS NULL OR lower(posicao_abreviacao) = lower(%s))
                   AND (%s IS NULL OR lower(clube_abreviacao) = lower(%s) OR clube ILIKE %s)
                   AND (%s IS NULL OR preco_atual <= %s)
                 ORDER BY preco_atual DESC, media DESC, apelido ASC
                 LIMIT %s;
                """,
                (
                    pos_filtro, pos_filtro,
                    clube_filtro, clube_filtro, clube_like,
                    preco_max, preco_max,
                    limite,
                ),
            )
            atletas = cur.fetchall()

        if not atletas and self.obter_rodada_aberta() is None:
            print("\nNão há rodada aberta no momento.")
            return

        imprimir_tabela(
            ["Rod.", "ID", "Atleta", "Clube", "Pos", "Situação", "Preço (C$)", "Média", "Últ. Pont."],
            atletas,
        )

    def ver_escalacao(self) -> None:
        id_tecnico = self.exigir_tecnico_ativo()
        if id_tecnico is None:
            return

        num_rodada = self.informar_rodada_alvo()
        if num_rodada is None:
            return

        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT e.num_rodada,
                       esq.nome,
                       e.status,
                       e.timestamp_confirmacao,
                       t.patrimonio,
                       COALESCE(SUM(ea.preco_pago), 0.00) AS custo_total
                  FROM escalacao e
                  JOIN esquema_tatico esq ON esq.id_esquema = e.id_esquema
                  JOIN tecnico t          ON t.id_tecnico   = e.id_tecnico
                  LEFT JOIN escalacao_atleta ea
                    ON ea.id_tecnico = e.id_tecnico
                   AND ea.num_rodada = e.num_rodada
                 WHERE e.id_tecnico = %s
                   AND e.num_rodada = %s
                 GROUP BY e.num_rodada, esq.nome, e.status, e.timestamp_confirmacao, t.patrimonio;
                """,
                (id_tecnico, num_rodada),
            )
            cabecalho = cur.fetchone()

            if cabecalho is None:
                print(f"\nVocê ainda não iniciou uma escalação na rodada {num_rodada}.")
                return

            print(
                f"\nRodada {cabecalho[0]} | Esquema: {cabecalho[1]} | Status: {cabecalho[2]} | "
                f"Custo: C$ {cabecalho[5]:.2f} / Patrimônio: C$ {cabecalho[4]:.2f}"
            )
            if cabecalho[3]:
                print(f"Confirmada em: {cabecalho[3]}")

            cur.execute(
                """
                SELECT a.id_atleta,
                       a.apelido,
                       p.abreviacao AS pos,
                       COALESCE(c.abreviacao, '---') AS clube,
                       s.nome AS situacao,
                       ea.preco_pago,
                       CASE WHEN ea.eh_capitao THEN 'SIM (1.5x)' ELSE '' END AS capitao
                  FROM escalacao_atleta ea
                  JOIN atleta   a ON a.id_atleta   = ea.id_atleta
                  JOIN posicao  p ON p.id_posicao  = a.id_posicao
                  JOIN situacao s ON s.id_situacao = a.id_situacao
                  LEFT JOIN clube c ON c.id_clube  = a.id_clube_atual
                 WHERE ea.id_tecnico = %s
                   AND ea.num_rodada = %s
                 ORDER BY p.id_posicao, a.apelido;
                """,
                (id_tecnico, num_rodada),
            )
            jogadores = cur.fetchall()

            cur.execute(
                """
                SELECT p.nome,
                       COALESCE(ep.quantidade, 0) AS exigido,
                       COUNT(esc.id_atleta)       AS escalado
                  FROM posicao p
                  JOIN escalacao e
                    ON e.id_tecnico = %s
                   AND e.num_rodada = %s
                  LEFT JOIN esquema_posicao ep
                    ON ep.id_esquema = e.id_esquema
                   AND ep.id_posicao = p.id_posicao
                  LEFT JOIN (
                      SELECT ea.id_atleta, a.id_posicao
                        FROM escalacao_atleta ea
                        JOIN atleta a ON a.id_atleta = ea.id_atleta
                       WHERE ea.id_tecnico = %s
                         AND ea.num_rodada = %s
                  ) esc ON esc.id_posicao = p.id_posicao
                 GROUP BY p.id_posicao, p.nome, ep.quantidade
                 ORDER BY p.id_posicao;
                """,
                (id_tecnico, num_rodada, id_tecnico, num_rodada),
            )
            resumo_pos = cur.fetchall()

        imprimir_tabela(
            ["ID", "Atleta", "Pos", "Clube", "Situação", "Preço Pago (C$)", "Capitão"],
            jogadores,
        )
        imprimir_tabela(["Posição", "Exigido pelo Esquema", "Escalado"], resumo_pos)

    def definir_esquema(self) -> None:
        id_tecnico = self.exigir_tecnico_ativo()
        if id_tecnico is None:
            return

        num_rodada = self.informar_rodada_alvo()
        if num_rodada is None:
            return

        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT e.id_esquema,
                       e.nome,
                       string_agg(p.abreviacao || ':' || ep.quantidade, ', ' ORDER BY p.id_posicao) AS vagas
                  FROM esquema_tatico e
                  LEFT JOIN esquema_posicao ep ON ep.id_esquema = e.id_esquema
                  LEFT JOIN posicao p          ON p.id_posicao  = ep.id_posicao
                 GROUP BY e.id_esquema, e.nome
                 ORDER BY e.id_esquema;
                """
            )
            esquemas = cur.fetchall()

        imprimir_tabela(["ID", "Esquema", "Distribuição"], esquemas)
        id_esquema = ler_inteiro("ID do esquema tático")
        if id_esquema is None:
            return

        try:
            with self.conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO escalacao (id_tecnico, num_rodada, id_esquema)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (id_tecnico, num_rodada) DO UPDATE
                       SET id_esquema = EXCLUDED.id_esquema;
                    """,
                    (id_tecnico, num_rodada, id_esquema),
                )
            self.conn.commit()
            print(f"\nEsquema tático atualizado para a rodada {num_rodada}.")
        except psycopg2.Error as err:
            tratar_erro_banco(self.conn, err)

    def incluir_atleta(self) -> None:
        id_tecnico = self.exigir_tecnico_ativo()
        if id_tecnico is None:
            return

        num_rodada = self.informar_rodada_alvo()
        if num_rodada is None:
            return

        id_atleta = ler_inteiro("ID do atleta a incluir")
        if id_atleta is None:
            return

        try:
            with self.conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO escalacao_atleta (
                        id_tecnico, num_rodada, id_atleta, preco_pago, eh_capitao
                    )
                    SELECT %s, %s, a.id_atleta, a.preco_atual, FALSE
                      FROM atleta a
                     WHERE a.id_atleta = %s;
                    """,
                    (id_tecnico, num_rodada, id_atleta),
                )
                inseridos = cur.rowcount

            if inseridos == 0:
                self.conn.rollback()
                print(f"\nAtleta com ID {id_atleta} não encontrado.")
                return

            self.conn.commit()
            print(f"\nAtleta {id_atleta} incluído na escalação da rodada {num_rodada}.")
        except psycopg2.Error as err:
            tratar_erro_banco(self.conn, err)

    def remover_atleta(self) -> None:
        id_tecnico = self.exigir_tecnico_ativo()
        if id_tecnico is None:
            return

        num_rodada = self.informar_rodada_alvo()
        if num_rodada is None:
            return

        id_atleta = ler_inteiro("ID do atleta a remover")
        if id_atleta is None:
            return

        try:
            with self.conn.cursor() as cur:
                cur.execute(
                    """
                    DELETE FROM escalacao_atleta
                     WHERE id_tecnico = %s
                       AND num_rodada = %s
                       AND id_atleta  = %s;
                    """,
                    (id_tecnico, num_rodada, id_atleta),
                )
                removidos = cur.rowcount

            if removidos == 0:
                self.conn.rollback()
                print(f"\nAtleta {id_atleta} não estava nesta escalação.")
                return

            self.conn.commit()
            print(f"\nAtleta {id_atleta} removido da escalação da rodada {num_rodada}.")
        except psycopg2.Error as err:
            tratar_erro_banco(self.conn, err)

    def definir_capitao(self) -> None:
        id_tecnico = self.exigir_tecnico_ativo()
        if id_tecnico is None:
            return

        num_rodada = self.informar_rodada_alvo()
        if num_rodada is None:
            return

        id_atleta = ler_inteiro("ID do atleta escalado para ser capitão")
        if id_atleta is None:
            return

        try:
            with self.conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE escalacao_atleta
                       SET eh_capitao = FALSE
                     WHERE id_tecnico = %s
                       AND num_rodada = %s
                       AND eh_capitao = TRUE;
                    """,
                    (id_tecnico, num_rodada),
                )
                cur.execute(
                    """
                    UPDATE escalacao_atleta
                       SET eh_capitao = TRUE
                     WHERE id_tecnico = %s
                       AND num_rodada = %s
                       AND id_atleta  = %s;
                    """,
                    (id_tecnico, num_rodada, id_atleta),
                )
                atualizados = cur.rowcount

            if atualizados == 0:
                self.conn.rollback()
                print(f"\nO atleta {id_atleta} não faz parte da sua escalação na rodada {num_rodada}.")
                return

            self.conn.commit()
            print(f"\nAtleta {id_atleta} definido como capitão da rodada {num_rodada}.")
        except psycopg2.Error as err:
            tratar_erro_banco(self.conn, err)

    def confirmar_escalacao(self) -> None:
        id_tecnico = self.exigir_tecnico_ativo()
        if id_tecnico is None:
            return

        num_rodada = self.informar_rodada_alvo()
        if num_rodada is None:
            return

        try:
            with self.conn.cursor() as cur:
                cur.execute(
                    "CALL sp_confirmar_escalacao(%s, %s::SMALLINT);",
                    (id_tecnico, num_rodada),
                )
            self.conn.commit()
            print(f"\nEscalação da rodada {num_rodada} confirmada com sucesso!")
        except psycopg2.Error as err:
            tratar_erro_banco(self.conn, err)

    def menu_ranking(self) -> None:
        while True:
            print("\n--- RANKING ---")
            print("1. Ranking acumulado de uma liga")
            print("2. Ranking por rodada de uma liga")
            print("0. Voltar")
            op = input("Opção: ").strip()

            if op == "1":
                self.exibir_ranking_acumulado()
            elif op == "2":
                self.exibir_ranking_rodada()
            elif op == "0":
                return
            else:
                print("Opção inválida.")

    def exibir_ranking_acumulado(self) -> None:
        self.listar_ligas()
        id_liga = ler_inteiro("ID da liga")
        if id_liga is None:
            return

        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT posicao, tecnico, nome_time, pontuacao_acumulada
                  FROM vw_ranking
                 WHERE id_liga = %s
                 ORDER BY posicao ASC, tecnico ASC;
                """,
                (id_liga,),
            )
            linhas = cur.fetchall()

        imprimir_tabela(["Pos.", "Técnico", "Time", "Pontos Acumulados"], linhas)

    def exibir_ranking_rodada(self) -> None:
        self.listar_ligas()
        id_liga = ler_inteiro("ID da liga")
        if id_liga is None:
            return

        num_rodada = ler_inteiro("Número da rodada")
        if num_rodada is None:
            return

        with self.conn.cursor() as cur:
            cur.execute(
                """
                WITH pontuacoes AS (
                    SELECT t.id_tecnico,
                           t.apelido AS tecnico,
                           t.nome_time,
                           COALESCE(e.status, 'não escalou') AS status_escalacao,
                           CASE
                               WHEN r.estado = 'consolidada'
                               THEN fn_pontuacao_escalacao(t.id_tecnico, r.numero)
                               ELSE 0.00
                           END AS pontuacao_rodada
                      FROM liga_participacao lp
                      JOIN tecnico t ON t.id_tecnico = lp.id_tecnico
                      JOIN rodada  r ON r.numero     = %s
                      LEFT JOIN escalacao e
                        ON e.id_tecnico = t.id_tecnico
                       AND e.num_rodada = r.numero
                     WHERE lp.id_liga = %s
                )
                SELECT RANK() OVER (ORDER BY pontuacao_rodada DESC) AS posicao,
                       tecnico,
                       nome_time,
                       status_escalacao,
                       ROUND(pontuacao_rodada, 2) AS pontuacao_rodada
                  FROM pontuacoes
                 ORDER BY posicao ASC, tecnico ASC;
                """,
                (num_rodada, id_liga),
            )
            linhas = cur.fetchall()

        imprimir_tabela(
            ["Pos.", "Técnico", "Time", "Escalação", f"Pontos (Rod. {num_rodada})"],
            linhas,
        )

            def menu_admin(self) -> None:
        while True:
            print("\n--- ADMINISTRAÇÃO ---")
            print("1. Listar rodadas e estados")
            print("2. Abrir rodada")
            print("3. Fechar mercado de uma rodada")
            print("4. Consolidar rodada")
            print("0. Voltar")
            op = input("Opção: ").strip()

            if op == "1":
                self.listar_rodadas()
            elif op == "2":
                self.abrir_rodada()
            elif op == "3":
                self.fechar_rodada()
            elif op == "4":
                self.consolidar_rodada()
            elif op == "0":
                return
            else:
                print("Opção inválida.")

    def listar_rodadas(self) -> None:
        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT r.numero,
                       r.estado,
                       COUNT(DISTINCT p.id_partida) AS partidas,
                       COUNT(DISTINCT e.id_tecnico) FILTER (WHERE e.status = 'confirmada') AS escalacoes_confirmadas
                  FROM rodada r
                  LEFT JOIN partida   p ON p.num_rodada = r.numero
                  LEFT JOIN escalacao e ON e.num_rodada = r.numero
                 GROUP BY r.numero, r.estado
                 ORDER BY r.numero;
                """
            )
            rodadas = cur.fetchall()

        imprimir_tabela(
            ["Rodada", "Estado", "Partidas", "Escalações Confirmadas"],
            rodadas,
        )

    def abrir_rodada(self) -> None:
        num_rodada = ler_inteiro("Número da rodada a abrir (1..38)")
        if num_rodada is None:
            return

        try:
            with self.conn.cursor() as cur:
                cur.execute(
                    "SELECT 1 FROM rodada WHERE numero = %s;",
                    (num_rodada,),
                )
                existe = cur.fetchone() is not None

                if existe:
                    cur.execute(
                        """
                        UPDATE rodada
                           SET estado = 'aberta'
                         WHERE numero = %s;
                        """,
                        (num_rodada,),
                    )
                else:
                    cur.execute(
                        """
                        INSERT INTO rodada (numero, estado)
                        VALUES (%s, 'aberta');
                        """,
                        (num_rodada,),
                    )
            self.conn.commit()
            print(f"\nRodada {num_rodada} aberta com sucesso!")
        except psycopg2.Error as err:
            tratar_erro_banco(self.conn, err)

    def fechar_rodada(self) -> None:
        rodada_aberta = self.obter_rodada_aberta()
        num_rodada = ler_inteiro("Número da rodada a fechar", padrao=rodada_aberta)
        if num_rodada is None:
            return

        try:
            with self.conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE rodada
                       SET estado = 'fechada'
                     WHERE numero = %s;
                    """,
                    (num_rodada,),
                )
                atualizadas = cur.rowcount

            if atualizadas == 0:
                self.conn.rollback()
                print(f"\nRodada {num_rodada} não encontrada.")
                return

            self.conn.commit()
            print(f"\nMercado da rodada {num_rodada} fechado com sucesso!")
        except psycopg2.Error as err:
            tratar_erro_banco(self.conn, err)

    def consolidar_rodada(self) -> None:
        num_rodada = ler_inteiro("Número da rodada a consolidar")
        if num_rodada is None:
            return

        try:
            with self.conn.cursor() as cur:
                cur.execute(
                    "CALL sp_consolidar_rodada(%s::SMALLINT);",
                    (num_rodada,),
                )
            self.conn.commit()
            print(
                f"\nRodada {num_rodada} consolidada com sucesso! "
                "Pontuações, valorizações e patrimônios foram atualizados."
            )
        except psycopg2.Error as err:
            tratar_erro_banco(self.conn, err)

    def executar(self) -> None:
        while True:
            tec = self.obter_tecnico_ativo()
            rodada_aberta = self.obter_rodada_aberta()

            print("\n" + "=" * 69)
            print("                  TRABALHO LBD - MENU")
            print("=" * 69)
            if tec:
                print(f"Técnico ativo : {tec[1]} (ID {tec[0]}) | Time: {tec[2]} | C$ {tec[3]:.2f}")
            else:
                print("Técnico ativo : (nenhum selecionado)")
            print(
                f"Mercado       : Rodada {rodada_aberta} ABERTA"
                if rodada_aberta is not None
                else "Mercado       : Fechado (nenhuma rodada aberta)"
            )
            print("-" * 69)
            print("1. Perfil e Ligas")
            print("2. Mercado e Escalação")
            print("3. Ranking")
            print("4. Admin (Rodadas)")
            print("0. Sair")

            op = input("Opção: ").strip()
            if op == "1":
                self.menu_perfil_e_ligas()
            elif op == "2":
                self.menu_mercado_e_escalacao()
            elif op == "3":
                self.menu_ranking()
            elif op == "4":
                self.menu_admin()
            elif op == "0":
                print("Encerrando Liga FACOM Fantasy.")
                return
            else:
                print("Opção inválida.")


def main() -> None:
    try:
        conn = conectar_banco()
    except psycopg2.Error as err:
        print(f"Erro ao conectar ao PostgreSQL: {err}", file=sys.stderr)
        sys.exit(1)

    try:
        Trabalho(conn).executar()
    except (KeyboardInterrupt, EOFError):
        print("\nAté logo!")
    finally:
        conn.close()


if __name__ == "__main__":
    main()