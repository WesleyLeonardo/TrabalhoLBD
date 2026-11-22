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
