SET search_path TO trabalholbd, public;
SET search_path TO trabalholbd, public;

------------
--- (a) ---
------------ 
CREATE OR REPLACE FUNCTION fn_pontuacao_atleta(
    p_id_atleta  INTEGER,
    p_num_rodada SMALLINT
)
RETURNS NUMERIC(10, 2)
LANGUAGE plpgsql
STABLE
SET search_path = trabalholbd, public
AS $$
DECLARE
    v_id_posicao     SMALLINT;
    v_pos_abrev      CHAR(3);
    v_id_clube       INTEGER;
    v_entrou         BOOLEAN;
    v_id_mandante    INTEGER;
    v_placar_mand    SMALLINT;
    v_placar_vis     SMALLINT;
    v_gols_pro       SMALLINT;
    v_gols_contra    SMALLINT;
    v_pontuacao      NUMERIC(10, 2);
BEGIN
    SELECT a.id_posicao, p.abreviacao
      INTO v_id_posicao, v_pos_abrev
      FROM atleta a
      JOIN posicao p ON p.id_posicao = a.id_posicao
     WHERE a.id_atleta = p_id_atleta;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Atleta com ID % não encontrado.', p_id_atleta;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM rodada WHERE numero = p_num_rodada) THEN
        RAISE EXCEPTION 'Rodada % não encontrada.', p_num_rodada;
    END IF;

    SELECT ar.id_clube, ar.entrou_em_campo
      INTO v_id_clube, v_entrou
      FROM atleta_rodada ar
     WHERE ar.id_atleta = p_id_atleta
       AND ar.num_rodada = p_num_rodada;

    -- Sem ganha 0 pontos
    IF NOT FOUND THEN
        RETURN 0.00;
    END IF;

    -- Pontuação do Técnico
    IF v_pos_abrev = 'tec' THEN
        SELECT pt.id_clube_mandante, pt.placar_mandante, pt.placar_visitante
          INTO v_id_mandante, v_placar_mand, v_placar_vis
          FROM partida pt
         WHERE pt.num_rodada = p_num_rodada
           AND pt.valida = TRUE
           AND pt.placar_mandante IS NOT NULL
           AND pt.placar_visitante IS NOT NULL
           AND (pt.id_clube_mandante = v_id_clube
                OR pt.id_clube_visitante = v_id_clube)
         LIMIT 1;

        IF NOT FOUND THEN
            RETURN 0.00;
        END IF;

        IF v_id_mandante = v_id_clube THEN
            v_gols_pro    := v_placar_mand;
            v_gols_contra := v_placar_vis;
        ELSE
            v_gols_pro    := v_placar_vis;
            v_gols_contra := v_placar_mand;
        END IF;

        IF v_gols_pro > v_gols_contra THEN
            RETURN 5.00;
        ELSIF v_gols_pro = v_gols_contra THEN
            RETURN 2.00;
        ELSE
            RETURN 0.00;
        END IF;
    END IF;

    -- Se não entrou: 0.
    IF NOT v_entrou THEN
        RETURN 0.00;
    END IF;

    -- Soma ponderada dos scouts permitidos para a posição em partidas válidas
    SELECT COALESCE(SUM(es.quantidade * ts.valor_pontos), 0.00)
      INTO v_pontuacao
      FROM estatistica_scout es
      JOIN partida pt
        ON pt.id_partida = es.id_partida
      JOIN tipo_scout ts
        ON ts.sigla = es.sigla_scout
      JOIN scout_posicao sp
        ON sp.sigla_scout = es.sigla_scout
       AND sp.id_posicao = v_id_posicao
     WHERE es.id_atleta = p_id_atleta
       AND pt.num_rodada = p_num_rodada
       AND pt.valida = TRUE;

    RETURN ROUND(v_pontuacao, 2);
END;
$$;

------------
--- (b) --- 
------------
CREATE OR REPLACE FUNCTION fn_pontuacao_escalacao(
    p_id_tecnico INTEGER,
    p_num_rodada SMALLINT
)
RETURNS NUMERIC(10, 2)
LANGUAGE plpgsql
STABLE
SET search_path = trabalholbd, public
AS $$
DECLARE
    v_status VARCHAR(12);
    v_total  NUMERIC(10, 2);
BEGIN
    IF NOT EXISTS (SELECT 1 FROM tecnico WHERE id_tecnico = p_id_tecnico) THEN
        RAISE EXCEPTION 'Técnico com ID % não encontrado.', p_id_tecnico;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM rodada WHERE numero = p_num_rodada) THEN
        RAISE EXCEPTION 'Rodada % não encontrada.', p_num_rodada;
    END IF;

    SELECT e.status
      INTO v_status
      FROM escalacao e
     WHERE e.id_tecnico = p_id_tecnico
       AND e.num_rodada = p_num_rodada;

    -- Técnico que não escalou ou não confirmou faz zero pontos
    IF NOT FOUND OR v_status <> 'confirmada' THEN
        RETURN 0.00;
    END IF;

    SELECT COALESCE(
               SUM(
                   CASE
                       WHEN ea.eh_capitao AND pos.abreviacao <> 'tec'
                       THEN fn_pontuacao_atleta(ea.id_atleta, p_num_rodada) * 1.5
                       ELSE fn_pontuacao_atleta(ea.id_atleta, p_num_rodada)
                   END
               ),
               0.00
           )
      INTO v_total
      FROM escalacao_atleta ea
      JOIN atleta a    ON a.id_atleta  = ea.id_atleta
      JOIN posicao pos ON pos.id_posicao = a.id_posicao
     WHERE ea.id_tecnico = p_id_tecnico
       AND ea.num_rodada = p_num_rodada;

    RETURN ROUND(v_total, 2);
END;
$$;

------------
--- (c) ---
------------
CREATE OR REPLACE FUNCTION fn_tg_validar_escalacao_atleta()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = trabalholbd, public
AS $$
DECLARE
    v_id_tecnico    INTEGER;
    v_num_rodada    SMALLINT;
    v_estado_rodada VARCHAR(12);
    v_status_esc    VARCHAR(12);
    v_apelido       VARCHAR(80);
    v_situacao_nome VARCHAR(20);
    v_pos_abrev     CHAR(3);
    v_patrimonio    NUMERIC(10, 2);
    v_custo_total   NUMERIC(10, 2);
BEGIN
    IF TG_OP = 'DELETE' THEN
        v_id_tecnico := OLD.id_tecnico;
        v_num_rodada := OLD.num_rodada;
    ELSE
        IF TG_OP = 'UPDATE' AND (NEW.id_tecnico <> OLD.id_tecnico OR NEW.num_rodada <> OLD.num_rodada) THEN
            RAISE EXCEPTION 'Não é permitido transferir um atleta entre escalações ou rodadas diferentes.';
        END IF;
        v_id_tecnico := NEW.id_tecnico;
        v_num_rodada := NEW.num_rodada;
    END IF;

    -- 1. Rodada deve estar aberta
    SELECT r.estado
      INTO v_estado_rodada
      FROM rodada r
     WHERE r.numero = v_num_rodada;

    IF v_estado_rodada <> 'aberta' THEN
        RAISE EXCEPTION
            'Não é possível alterar atletas da escalação na rodada %: o mercado não está aberto (estado atual: "%").',
            v_num_rodada, v_estado_rodada;
    END IF;

    -- 2. Escalação não pode estar confirmada
    SELECT e.status
      INTO v_status_esc
      FROM escalacao e
     WHERE e.id_tecnico = v_id_tecnico
       AND e.num_rodada = v_num_rodada;

    IF v_status_esc = 'confirmada' THEN
        RAISE EXCEPTION
            'Não é possível incluir, alterar ou remover atletas: a escalação da rodada % já está confirmada.',
            v_num_rodada;
    END IF;

    IF TG_OP = 'DELETE' THEN
        RETURN NULL;
    END IF;

    -- 3. Atleta em situação 'provável' ou 'dúvida'
    SELECT a.apelido, s.nome, p.abreviacao
      INTO v_apelido, v_situacao_nome, v_pos_abrev
      FROM atleta a
      JOIN situacao s ON s.id_situacao = a.id_situacao
      JOIN posicao  p ON p.id_posicao  = a.id_posicao
     WHERE a.id_atleta = NEW.id_atleta;

    IF lower(v_situacao_nome) NOT IN ('provável', 'dúvida') THEN
        RAISE EXCEPTION
            'O atleta "%" (ID %) não pode ser escalado porque está na situação "%". Apenas atletas "provável" ou "dúvida" são permitidos.',
            v_apelido, NEW.id_atleta, v_situacao_nome;
    END IF;

    IF NEW.eh_capitao AND v_pos_abrev = 'tec' THEN
        RAISE EXCEPTION
            'O técnico real "%" (ID %) não pode ser escolhido como capitão da escalação.',
            v_apelido, NEW.id_atleta;
    END IF;

    -- 4. Soma dos preços não pode ser mais que o valor atual
    SELECT t.patrimonio
      INTO v_patrimonio
      FROM tecnico t
     WHERE t.id_tecnico = v_id_tecnico;

    SELECT COALESCE(SUM(ea.preco_pago), 0.00)
      INTO v_custo_total
      FROM escalacao_atleta ea
     WHERE ea.id_tecnico = v_id_tecnico
       AND ea.num_rodada = v_num_rodada;

    IF v_custo_total > v_patrimonio THEN
        RAISE EXCEPTION
            'Saldo Insucifiente: o custo total da escalação (C$ %) ultrapassa o saldo disponível do técnico (C$ %).',
            to_char(v_custo_total, 'FM999999990.00'),
            to_char(v_patrimonio,  'FM999999990.00');
    END IF;

    RETURN NULL;
END;
$$;

DROP TRIGGER IF EXISTS tg_validar_escalacao_atleta ON escalacao_atleta;
CREATE TRIGGER tg_validar_escalacao_atleta
    AFTER INSERT OR UPDATE OR DELETE ON escalacao_atleta
    FOR EACH ROW
    EXECUTE FUNCTION fn_tg_validar_escalacao_atleta();

CREATE OR REPLACE FUNCTION fn_tg_validar_escalacao()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = trabalholbd, public
AS $$
DECLARE
    v_num_rodada    SMALLINT;
    v_estado_rodada VARCHAR(12);
BEGIN
    v_num_rodada := CASE WHEN TG_OP = 'DELETE' THEN OLD.num_rodada ELSE NEW.num_rodada END;

    SELECT r.estado
      INTO v_estado_rodada
      FROM rodada r
     WHERE r.numero = v_num_rodada;

    IF v_estado_rodada <> 'aberta' THEN
        RAISE EXCEPTION
            'Não é possível criar, alterar ou excluir escalação na rodada %: mercado não aberto (estado atual: "%").',
            v_num_rodada, v_estado_rodada;
    END IF;

    IF TG_OP = 'INSERT' AND NEW.status = 'confirmada' THEN
        RAISE EXCEPTION
            'Uma escalação deve ser criada em edição e confirmada via procedure sp_confirmar_escalacao';
    END IF;

    IF TG_OP = 'UPDATE' THEN
        IF OLD.id_tecnico <> NEW.id_tecnico OR OLD.num_rodada <> NEW.num_rodada THEN
            RAISE EXCEPTION 'Não é permitido alterar o técnico ou a rodada de uma escalação existente.';
        END IF;
        IF OLD.status = 'confirmada' THEN
            RAISE EXCEPTION
                'A escalação da rodada % já está confirmada e não pode mais ser altereada.',
                OLD.num_rodada;
        END IF;
    END IF;

    IF TG_OP = 'DELETE' AND OLD.status = 'confirmada' THEN
        RAISE EXCEPTION
            'A escalação da rodada % já foi confirmada e não pode ser excluída.',
            OLD.num_rodada;
    END IF;

    RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
END;
$$;

DROP TRIGGER IF EXISTS tg_validar_escalacao ON escalacao;
CREATE TRIGGER tg_validar_escalacao
    BEFORE INSERT OR UPDATE OR DELETE ON escalacao
    FOR EACH ROW
    EXECUTE FUNCTION fn_tg_validar_escalacao();

------------
--- (d) ---
------------
CREATE OR REPLACE FUNCTION fn_tg_integridade_scout()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = trabalholbd, public
AS $$
DECLARE
    v_num_rodada    SMALLINT;
    v_estado_rodada VARCHAR(12);
    v_valida        BOOLEAN;
    v_id_posicao    SMALLINT;
    v_pos_nome      VARCHAR(30);
    v_apelido       VARCHAR(80);
BEGIN
    IF TG_OP = 'DELETE' OR (TG_OP = 'UPDATE' AND NEW.id_partida <> OLD.id_partida) THEN
        SELECT pt.num_rodada, r.estado
          INTO v_num_rodada, v_estado_rodada
          FROM partida pt
          JOIN rodada  r ON r.numero = pt.num_rodada
         WHERE pt.id_partida = OLD.id_partida;

        IF v_estado_rodada = 'consolidada' THEN
            RAISE EXCEPTION
                'Não é possível alterar ou remover scouts da rodada %: a rodada já está consolidada',
                v_num_rodada;
        END IF;

        IF TG_OP = 'DELETE' THEN
            RETURN OLD;
        END IF;
    END IF;

    SELECT pt.num_rodada, pt.valida, r.estado
      INTO v_num_rodada, v_valida, v_estado_rodada
      FROM partida pt
      JOIN rodada  r ON r.numero = pt.num_rodada
     WHERE pt.id_partida = NEW.id_partida;

    IF v_estado_rodada = 'consolidada' THEN
        RAISE EXCEPTION
            'Não é possível inserir ou alterar scouts na rodada %: a rodada já está consolidada',
            v_num_rodada;
    END IF;

    IF NOT v_valida THEN
        RAISE EXCEPTION
            'Não é permitido registrar scout na partida % (rodada %): a partida está marcada como não válida ou adiada.',
            NEW.id_partida, v_num_rodada;
    END IF;

    SELECT a.id_posicao, p.nome, a.apelido
      INTO v_id_posicao, v_pos_nome, v_apelido
      FROM atleta a
      JOIN posicao p ON p.id_posicao = a.id_posicao
     WHERE a.id_atleta = NEW.id_atleta;

    IF NOT EXISTS (
        SELECT 1
          FROM scout_posicao sp
         WHERE sp.sigla_scout = NEW.sigla_scout
           AND sp.id_posicao  = v_id_posicao
    ) THEN
        RAISE EXCEPTION
            'O scout "%" não é permitido para a posição "%" (atleta "%", ID %).',
            NEW.sigla_scout, v_pos_nome, v_apelido, NEW.id_atleta;
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS tg_integridade_scout ON estatistica_scout;
CREATE TRIGGER tg_integridade_scout
    BEFORE INSERT OR UPDATE OR DELETE ON estatistica_scout
    FOR EACH ROW
    EXECUTE FUNCTION fn_tg_integridade_scout();

CREATE OR REPLACE FUNCTION fn_tg_transicao_rodada()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = trabalholbd, public
AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        IF OLD.estado = 'consolidada' THEN
            RAISE EXCEPTION 'Não é possível excluir a rodada %: rodadas consolidadas são imutáveis.', OLD.numero;
        END IF;
        RETURN OLD;
    END IF;

    IF OLD.estado = 'consolidada' AND NEW.estado <> 'consolidada' THEN
        RAISE EXCEPTION
            'Não é possível alterar o estado da rodada %: rodadas consolidadas são imutáveis',
            OLD.numero;
    END IF;

    IF OLD.estado = 'aberta' AND NEW.estado = 'consolidada' THEN
        RAISE EXCEPTION
            'A rodada % não pode passar diretamente de "aberta" para "consolidada"; é obrigatório fechá-la antes.',
            OLD.numero;
    END IF;

    IF OLD.estado = 'fechada' AND NEW.estado = 'aberta' THEN
        RAISE EXCEPTION
            'A rodada % já foi fechada e não pode retornar ao estado "aberta".',
            OLD.numero;
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS tg_transicao_rodada ON rodada;
CREATE TRIGGER tg_transicao_rodada
    BEFORE UPDATE OR DELETE ON rodada
    FOR EACH ROW
    EXECUTE FUNCTION fn_tg_transicao_rodada();


------------
--- (e) ---
------------
CREATE OR REPLACE PROCEDURE sp_confirmar_escalacao(
    p_id_tecnico INTEGER,
    p_num_rodada SMALLINT
)
LANGUAGE plpgsql
SET search_path = trabalholbd, public
AS $$
DECLARE
    v_estado_rodada  VARCHAR(12);
    v_id_esquema     SMALLINT;
    v_nome_esquema   VARCHAR(10);
    v_status_esc     VARCHAR(12);
    v_total_esquema  INTEGER;
    v_qtd_cap_atleta INTEGER;
    v_qtd_cap_tec    INTEGER;
    v_patrimonio     NUMERIC(10, 2);
    v_custo_total    NUMERIC(10, 2);
    v_invalido       RECORD;
    v_pos            RECORD;
BEGIN
    SELECT r.estado
      INTO v_estado_rodada
      FROM rodada r
     WHERE r.numero = p_num_rodada;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Rodada % não encontrada.', p_num_rodada;
    END IF;

    IF v_estado_rodada <> 'aberta' THEN
        RAISE EXCEPTION
            'Não é possível confirmar a escalação da rodada %: o mercado não está aberto (estado atual: "%").',
            p_num_rodada, v_estado_rodada;
    END IF;

    SELECT e.id_esquema, esq.nome, e.status
      INTO v_id_esquema, v_nome_esquema, v_status_esc
      FROM escalacao e
      JOIN esquema_tatico esq ON esq.id_esquema = e.id_esquema
     WHERE e.id_tecnico = p_id_tecnico
       AND e.num_rodada = p_num_rodada
       FOR UPDATE OF e;

    IF NOT FOUND THEN
        RAISE EXCEPTION
            'Escalação não encontrada para o técnico % na rodada %.',
            p_id_tecnico, p_num_rodada;
    END IF;

    IF v_status_esc = 'confirmada' THEN
        RAISE EXCEPTION
            'A escalação do técnico % na rodada % já está confirmada.',
            p_id_tecnico, p_num_rodada;
    END IF;

    SELECT COALESCE(SUM(ep.quantidade), 0)
      INTO v_total_esquema
      FROM esquema_posicao ep
     WHERE ep.id_esquema = v_id_esquema;

    IF v_total_esquema <> 12 THEN
        RAISE EXCEPTION
            'Esquema tático "%" (ID %) mal configurado: soma de vagas igual a % (esperado: 12).',
            v_nome_esquema, v_id_esquema, v_total_esquema;
    END IF;

    SELECT a.id_atleta, a.apelido, s.nome AS situacao_nome
      INTO v_invalido
      FROM escalacao_atleta ea
      JOIN atleta a ON a.id_atleta = ea.id_atleta
      JOIN situacao s ON s.id_situacao = a.id_situacao
     WHERE ea.id_tecnico = p_id_tecnico
       AND ea.num_rodada = p_num_rodada
       AND lower(s.nome) NOT IN ('provável', 'dúvida')
     LIMIT 1;

    IF FOUND THEN
        RAISE EXCEPTION
            'Não é possível confirmar, o atleta "%" (ID %) está na situação "%". Removr ou substituir antes de confirmar.',
            v_invalido.apelido, v_invalido.id_atleta, v_invalido.situacao_nome;
    END IF;

    FOR v_pos IN
        SELECT p.id_posicao,
               p.nome AS nome_posicao,
               COALESCE(ep.quantidade, 0) AS qtd_exigida,
               COUNT(esc.id_atleta)       AS qtd_escalada
          FROM posicao p
          LEFT JOIN esquema_posicao ep
            ON ep.id_posicao = p.id_posicao
           AND ep.id_esquema = v_id_esquema
          LEFT JOIN (
              SELECT ea.id_atleta, a.id_posicao
                FROM escalacao_atleta ea
                JOIN atleta a ON a.id_atleta = ea.id_atleta
               WHERE ea.id_tecnico = p_id_tecnico
                 AND ea.num_rodada = p_num_rodada
          ) esc ON esc.id_posicao = p.id_posicao
         GROUP BY p.id_posicao, p.nome, ep.quantidade
         ORDER BY p.id_posicao
    LOOP
        IF v_pos.qtd_escalada <> v_pos.qtd_exigida THEN
            RAISE EXCEPTION
                'Escalação incompatível com o esquema %: a posição "%" exige % escolhido(s), mas só há % na escalação.',
                v_nome_esquema, v_pos.nome_posicao, v_pos.qtd_exigida, v_pos.qtd_escalada;
        END IF;
    END LOOP;

    SELECT COUNT(*) FILTER (WHERE ea.eh_capitao AND p.abreviacao <> 'tec'),
           COUNT(*) FILTER (WHERE ea.eh_capitao AND p.abreviacao =  'tec')
      INTO v_qtd_cap_atleta, v_qtd_cap_tec
      FROM escalacao_atleta ea
      JOIN atleta  a ON a.id_atleta  = ea.id_atleta
      JOIN posicao p ON p.id_posicao = a.id_posicao
     WHERE ea.id_tecnico = p_id_tecnico
       AND ea.num_rodada = p_num_rodada;

    IF v_qtd_cap_tec > 0 THEN
        RAISE EXCEPTION 'O técnico não pode ser escolhido como capitão da escalação.';
    END IF;

    IF v_qtd_cap_atleta <> 1 THEN
        RAISE EXCEPTION
            'A escalação confirmada deve possuir somente 1 capitão entre os 11 atletas (encontrados: %).',
            v_qtd_cap_atleta;
    END IF;

    SELECT t.patrimonio
      INTO v_patrimonio
      FROM tecnico t
     WHERE t.id_tecnico = p_id_tecnico
       FOR UPDATE;

    SELECT COALESCE(SUM(ea.preco_pago), 0.00)
      INTO v_custo_total
      FROM escalacao_atleta ea
     WHERE ea.id_tecnico = p_id_tecnico
       AND ea.num_rodada = p_num_rodada;

    IF v_custo_total > v_patrimonio THEN
        RAISE EXCEPTION
            'Não é possível confirmar: o custo total da escalação (C$ %) ultrapassa o patrimônio disponível (C$ %).',
            to_char(v_custo_total, 'FM999999990.00'),
            to_char(v_patrimonio,  'FM999999990.00');
    END IF;

    UPDATE escalacao
       SET status               = 'confirmada',
           timestamp_confirmacao = CURRENT_TIMESTAMP
     WHERE id_tecnico = p_id_tecnico
       AND num_rodada = p_num_rodada;
END;
$$;

------------
--- (f) --- 
------------
CREATE OR REPLACE PROCEDURE sp_entrar_liga(
    p_id_tecnico     INTEGER,
    p_id_liga        INTEGER,
    p_codigo_convite VARCHAR DEFAULT NULL
)
LANGUAGE plpgsql
SET search_path = trabalholbd, public
AS $$
DECLARE
    v_nome_liga     VARCHAR(100);
    v_publica       BOOLEAN;
    v_codigo_real   VARCHAR(32);
    v_limite        INTEGER;
    v_qtd_atual     INTEGER;
BEGIN
    IF NOT EXISTS (SELECT 1 FROM tecnico WHERE id_tecnico = p_id_tecnico) THEN
        RAISE EXCEPTION 'Técnico com ID % não encontrado.', p_id_tecnico;
    END IF;

    SELECT l.nome, l.publica, l.codigo_convite, l.limite_participantes
      INTO v_nome_liga, v_publica, v_codigo_real, v_limite
      FROM liga l
     WHERE l.id_liga = p_id_liga
       FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Liga com ID % não encontrada.', p_id_liga;
    END IF;

    IF EXISTS (
        SELECT 1
          FROM liga_participacao lp
         WHERE lp.id_tecnico = p_id_tecnico
           AND lp.id_liga    = p_id_liga
    ) THEN
        RAISE EXCEPTION 'O técnico já participa da liga "%".', v_nome_liga;
    END IF;

    IF NOT v_publica THEN
        IF p_codigo_convite IS NULL OR btrim(p_codigo_convite) = '' THEN
            RAISE EXCEPTION
                'A liga "%" é privada necessita código de convite.',
                v_nome_liga;
        END IF;

        IF p_codigo_convite <> v_codigo_real THEN
            RAISE EXCEPTION
                'Código inválido para "%".',
                v_nome_liga;
        END IF;
    END IF;

    SELECT COUNT(*)
      INTO v_qtd_atual
      FROM liga_participacao lp
     WHERE lp.id_liga = p_id_liga;

    IF v_qtd_atual >= v_limite THEN
        RAISE EXCEPTION
            'A liga "%" já atingiu o limite máximo de % participante(s).',
            v_nome_liga, v_limite;
    END IF;

    INSERT INTO liga_participacao (id_tecnico, id_liga, data_entrada)
    VALUES (p_id_tecnico, p_id_liga, CURRENT_TIMESTAMP);
END;
$$;

------------
--- (g) ---
------------
CREATE OR REPLACE PROCEDURE sp_consolidar_rodada(
    p_num_rodada SMALLINT
)
LANGUAGE plpgsql
SET search_path = trabalholbd, public
AS $$
DECLARE
    v_estado_rodada VARCHAR(12);
    v_partidas_sem  INTEGER;
    v_rec           RECORD;
    v_esc           RECORD;
    v_pontuacao     NUMERIC(10, 2);
    v_media_previa  NUMERIC(12, 6);
    v_variacao      NUMERIC(10, 2);
    v_preco_novo    NUMERIC(10, 2);
BEGIN
    SELECT r.estado
      INTO v_estado_rodada
      FROM rodada r
     WHERE r.numero = p_num_rodada
       FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Rodada % não encontrada.', p_num_rodada;
    END IF;

    IF v_estado_rodada = 'consolidada' THEN
        RAISE EXCEPTION
            'A rodada % já foi consolidada e não pode ser consolidada novamente.',
            p_num_rodada;
    END IF;

    IF v_estado_rodada <> 'fechada' THEN
        RAISE EXCEPTION
            'A rodada % não pode ser consolidada no estado "%". É necessário fechá-la antes.',
            p_num_rodada, v_estado_rodada;
    END IF;

    SELECT COUNT(*)
      INTO v_partidas_sem
      FROM partida pt
     WHERE pt.num_rodada = p_num_rodada
       AND pt.valida = TRUE
       AND (pt.placar_mandante IS NULL OR pt.placar_visitante IS NULL);

    IF v_partidas_sem > 0 THEN
        RAISE EXCEPTION
            'Não é possível consolidar a rodada %: existem % partida(s) válida(s) sem placar registrado.',
            p_num_rodada, v_partidas_sem;
    END IF;

    INSERT INTO atleta_rodada (id_atleta, num_rodada, id_clube, preco, entrou_em_campo)
    SELECT a.id_atleta, p_num_rodada, a.id_clube_atual, a.preco_atual, FALSE
      FROM atleta a
     WHERE a.id_clube_atual IS NOT NULL
    ON CONFLICT (id_atleta, num_rodada) DO NOTHING;

    FOR v_rec IN
        SELECT ar.id_atleta,
               ar.entrou_em_campo,
               a.preco_atual
          FROM atleta_rodada ar
          JOIN atleta a ON a.id_atleta = ar.id_atleta
         WHERE ar.num_rodada = p_num_rodada
         ORDER BY ar.id_atleta
           FOR UPDATE OF a, ar
    LOOP
        IF v_rec.entrou_em_campo THEN
            v_pontuacao := fn_pontuacao_atleta(v_rec.id_atleta, p_num_rodada);

            SELECT AVG(fn_pontuacao_atleta(ar_ant.id_atleta, ar_ant.num_rodada))
              INTO v_media_previa
              FROM atleta_rodada ar_ant
              JOIN rodada r_ant ON r_ant.numero = ar_ant.num_rodada
             WHERE ar_ant.id_atleta = v_rec.id_atleta
               AND ar_ant.entrou_em_campo = TRUE
               AND r_ant.estado = 'consolidada';

            IF v_media_previa IS NULL THEN
                v_variacao := 0.00;
            ELSE
                v_variacao := ROUND(0.10 * (v_pontuacao - v_media_previa), 2);
                v_variacao := GREATEST(-1.50, LEAST(1.50, v_variacao));
            END IF;

            v_preco_novo := GREATEST(1.00, ROUND(v_rec.preco_atual + v_variacao, 2));

            UPDATE atleta
               SET preco_atual = v_preco_novo
             WHERE id_atleta = v_rec.id_atleta;

            UPDATE atleta_rodada
               SET preco = v_preco_novo
             WHERE id_atleta  = v_rec.id_atleta
               AND num_rodada = p_num_rodada;
        ELSE
            UPDATE atleta_rodada
               SET preco = v_rec.preco_atual
             WHERE id_atleta  = v_rec.id_atleta
               AND num_rodada = p_num_rodada;
        END IF;
    END LOOP;

    FOR v_esc IN
        SELECT e.id_tecnico,
               COALESCE(SUM(a.preco_atual - ea.preco_pago), 0.00) AS delta_patrimonio
          FROM escalacao e
          JOIN escalacao_atleta ea
            ON ea.id_tecnico = e.id_tecnico
           AND ea.num_rodada = e.num_rodada
          JOIN atleta a
            ON a.id_atleta = ea.id_atleta
         WHERE e.num_rodada = p_num_rodada
           AND e.status = 'confirmada'
         GROUP BY e.id_tecnico
         ORDER BY e.id_tecnico
    LOOP
        UPDATE tecnico
           SET patrimonio = ROUND(patrimonio + v_esc.delta_patrimonio, 2)
         WHERE id_tecnico = v_esc.id_tecnico;
    END LOOP;

    UPDATE rodada
       SET estado = 'consolidada'
     WHERE numero = p_num_rodada;
END;
$$;