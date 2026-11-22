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