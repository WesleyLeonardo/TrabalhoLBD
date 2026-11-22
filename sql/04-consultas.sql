SET search_path TO trabalholbd, public;

------------
--- (a) ---
------------
CREATE OR REPLACE VIEW vw_mercado AS
WITH pontuacoes_consolidadas AS (
    SELECT ar.id_atleta,
           ar.num_rodada,
           fn_pontuacao_atleta(ar.id_atleta, ar.num_rodada) AS pontuacao
      FROM atleta_rodada ar
      JOIN rodada r ON r.numero = ar.num_rodada
     WHERE r.estado = 'consolidada'
       AND ar.entrou_em_campo = TRUE
),
medias AS (
    SELECT id_atleta,
           ROUND(AVG(pontuacao), 2) AS media
      FROM pontuacoes_consolidadas
     GROUP BY id_atleta
),
ultima_atuacao AS (
    SELECT DISTINCT ON (id_atleta)
           id_atleta,
           pontuacao AS pontuacao_ultima_rodada
      FROM pontuacoes_consolidadas
     ORDER BY id_atleta, num_rodada DESC
)
SELECT r.numero AS rodada_aberta,
       a.id_atleta,
       a.apelido,
       c.nome AS clube,
       c.abreviacao AS clube_abreviacao,
       p.nome AS posicao,
       p.abreviacao AS posicao_abreviacao,
       s.nome AS situacao,
       a.preco_atual,
       COALESCE(m.media, 0.00) AS media,
       u.pontuacao_ultima_rodada
  FROM rodada r
 CROSS JOIN atleta a
  JOIN clube c ON c.id_clube = a.id_clube_atual
  JOIN posicao p ON p.id_posicao = a.id_posicao
  JOIN situacao s ON s.id_situacao = a.id_situacao
  LEFT JOIN medias m ON m.id_atleta = a.id_atleta
  LEFT JOIN ultima_atuacao u ON u.id_atleta = a.id_atleta
 WHERE r.estado = 'aberta'
   AND lower(s.nome) IN ('provável', 'dúvida');

-- Consulta de verificação
SELECT *
  FROM vw_mercado
 ORDER BY preco_atual DESC, apelido ASC;

------------
--- (b) ---
------------
CREATE OR REPLACE VIEW vw_ranking AS
WITH pontos_confirmados AS (
    SELECT e.id_tecnico,
           SUM(fn_pontuacao_escalacao(e.id_tecnico, e.num_rodada)) AS pontuacao_acumulada
      FROM escalacao e
      JOIN rodada r ON r.numero = e.num_rodada
     WHERE e.status = 'confirmada'
       AND r.estado = 'consolidada'
     GROUP BY e.id_tecnico
),
pontuacao_por_tecnico AS (
    SELECT t.id_tecnico,
           t.apelido,
           t.nome_time,
           COALESCE(pc.pontuacao_acumulada, 0.00) AS pontuacao_acumulada
      FROM tecnico t
      LEFT JOIN pontos_confirmados pc ON pc.id_tecnico = t.id_tecnico
)
SELECT l.id_liga,
       l.nome AS nome_liga,
       pt.id_tecnico,
       pt.apelido AS tecnico,
       pt.nome_time,
       ROUND(pt.pontuacao_acumulada, 2) AS pontuacao_acumulada,
       RANK() OVER (
           PARTITION BY l.id_liga
           ORDER BY pt.pontuacao_acumulada DESC
       )                                AS posicao
  FROM liga l
  JOIN liga_participacao lp ON lp.id_liga = l.id_liga
  JOIN pontuacao_por_tecnico pt ON pt.id_tecnico = lp.id_tecnico;

-- Consulta de verificação
SELECT *
  FROM vw_ranking
 ORDER BY id_liga, posicao, tecnico;

------------
--- (c) --- Fiquei em dúvida se era para fazer com visão ou não. Pois não pediu para criar visão...
------------
WITH desempenho AS (
    SELECT a.id_atleta,
           a.apelido,
           COALESCE(c.nome, 'Sem clube') AS clube,
           p.id_posicao,
           p.nome AS posicao,
           a.preco_atual,
           COUNT(*) AS rodadas_jogadas,
           AVG(fn_pontuacao_atleta(ar.id_atleta, ar.num_rodada)) AS media_pontos
      FROM atleta_rodada ar
      JOIN rodada  r ON r.numero = ar.num_rodada
      JOIN atleta  a ON a.id_atleta = ar.id_atleta
      JOIN posicao p ON p.id_posicao = a.id_posicao
      LEFT JOIN clube c ON c.id_clube = a.id_clube_atual
     WHERE r.estado = 'consolidada'
       AND ar.entrou_em_campo = TRUE
     GROUP BY a.id_atleta, a.apelido, c.nome, p.id_posicao, p.nome, a.preco_atual
    HAVING COUNT(*) >= 3
),
ranqueados AS (
    SELECT posicao,
           id_posicao,
           id_atleta,
           apelido,
           clube,
           rodadas_jogadas,
           ROUND(media_pontos, 2) AS media_pontos,
           preco_atual,
           ROUND(media_pontos / preco_atual, 4) AS custo_beneficio,
           ROW_NUMBER() OVER (
               PARTITION BY id_posicao
               ORDER BY (media_pontos / preco_atual) DESC,
                        media_pontos DESC,
                        apelido ASC
           ) AS pos_ranking
      FROM desempenho
)
SELECT posicao,
       pos_ranking,
       id_atleta,
       apelido,
       clube,
       rodadas_jogadas,
       media_pontos,
       preco_atual,
       custo_beneficio
  FROM ranqueados
 WHERE pos_ranking <= 5
 ORDER BY id_posicao, pos_ranking;


------------
--- (d) ---
------------
SELECT r.numero AS num_rodada,
       t.id_tecnico,
       t.apelido AS tecnico,
       t.nome_time,
       fn_pontuacao_escalacao(e.id_tecnico, e.num_rodada) AS pontuacao,
       cap.apelido AS capitao,
       e.timestamp_confirmacao
  FROM rodada r
  JOIN escalacao e
    ON e.num_rodada = r.numero
   AND e.status = 'confirmada'
  JOIN tecnico t
    ON t.id_tecnico = e.id_tecnico
  JOIN escalacao_atleta ea
    ON ea.id_tecnico = e.id_tecnico
   AND ea.num_rodada = e.num_rodada
   AND ea.eh_capitao = TRUE
  JOIN atleta cap
    ON cap.id_atleta = ea.id_atleta
 WHERE r.numero = 1             
   AND r.estado = 'consolidada'
 ORDER BY pontuacao DESC,
          e.timestamp_confirmacao ASC
 LIMIT 1;

------------
--- (e) ---
------------
WITH ultimas_5_rodadas AS (
    SELECT numero
      FROM rodada
     WHERE estado = 'consolidada'
     ORDER BY numero DESC
     LIMIT 5
),
participacoes_clube AS (
    SELECT pt.id_clube_mandante AS id_clube,
           pt.placar_visitante  AS gols_sofridos
      FROM partida pt
      JOIN ultimas_5_rodadas u5 ON u5.numero = pt.num_rodada
     WHERE pt.valida = TRUE
       AND pt.placar_mandante IS NOT NULL
       AND pt.placar_visitante IS NOT NULL
    UNION ALL

    SELECT pt.id_clube_visitante AS id_clube,
           pt.placar_mandante AS gols_sofridos
      FROM partida pt
      JOIN ultimas_5_rodadas u5 ON u5.numero = pt.num_rodada
     WHERE pt.valida = TRUE
       AND pt.placar_mandante IS NOT NULL
       AND pt.placar_visitante IS NOT NULL
)
SELECT c.id_clube,
       c.nome AS clube,
       c.abreviacao,
       COUNT(*) AS jogos_disputados,
       COUNT(*) FILTER (WHERE pc.gols_sofridos = 0) AS jogos_sem_sofrer_gol,
       SUM(pc.gols_sofridos) AS gols_sofridos_periodo
  FROM participacoes_clube pc
  JOIN clube c ON c.id_clube = pc.id_clube
 GROUP BY c.id_clube, c.nome, c.abreviacao
 ORDER BY jogos_sem_sofrer_gol DESC
 FETCH FIRST 1 ROW WITH TIES;

------------
--- (f) ---
------------
SELECT l.id_liga,
       l.nome AS nome_liga,
       a.id_atleta,
       a.apelido AS atleta,
       p.nome AS posicao,
       COUNT(*) AS vezes_capitao
  FROM liga l
  JOIN liga_participacao lp
    ON lp.id_liga = l.id_liga
  JOIN escalacao e
    ON e.id_tecnico = lp.id_tecnico
   AND e.status = 'confirmada'
  JOIN escalacao_atleta ea
    ON ea.id_tecnico = e.id_tecnico
   AND ea.num_rodada = e.num_rodada
   AND ea.eh_capitao = TRUE
  JOIN atleta a
    ON a.id_atleta = ea.id_atleta
  JOIN posicao p
    ON p.id_posicao = a.id_posicao
 WHERE l.id_liga = 1
 GROUP BY l.id_liga, l.nome, a.id_atleta, a.apelido, p.nome
 ORDER BY vezes_capitao DESC
 FETCH FIRST 1 ROW WITH TIES;

------------
--- (g) ---
------------
SELECT t.id_tecnico,
       t.apelido AS tecnico,
       t.nome_time
  FROM tecnico t
 WHERE NOT EXISTS (
     SELECT 1
       FROM escalacao e
       JOIN escalacao_atleta ea
         ON ea.id_tecnico = e.id_tecnico
        AND ea.num_rodada = e.num_rodada
       JOIN atleta a
         ON a.id_atleta = ea.id_atleta
       LEFT JOIN atleta_rodada ar
         ON ar.id_atleta  = ea.id_atleta
        AND ar.num_rodada = ea.num_rodada
      WHERE e.id_tecnico = t.id_tecnico
        AND e.status = 'confirmada'
        AND COALESCE(ar.id_clube, a.id_clube_atual) = 262
 )
 ORDER BY t.apelido;

------------
--- (h) ---
------------
WITH pontuacoes_rodada AS (
    SELECT ar.id_atleta,
           a.apelido,
           a.id_posicao,
           p.nome AS posicao,
           ar.num_rodada,
           fn_pontuacao_atleta(ar.id_atleta, ar.num_rodada) AS pontuacao
      FROM atleta_rodada ar
      JOIN rodada  r ON r.numero = ar.num_rodada
      JOIN atleta  a ON a.id_atleta = ar.id_atleta
      JOIN posicao p ON p.id_posicao = a.id_posicao
     WHERE r.estado = 'consolidada'
       AND ar.entrou_em_campo = TRUE
),
com_media_posicao AS (
    SELECT pr.id_atleta,
           pr.apelido,
           pr.posicao,
           pr.num_rodada,
           pr.pontuacao,
           AVG(pr.pontuacao) OVER (
               PARTITION BY pr.num_rodada, pr.id_posicao
           ) AS media_posicao_rodada
      FROM pontuacoes_rodada pr
)
SELECT id_atleta,
       apelido,
       posicao,
       COUNT(*) AS rodadas_jogadas,
       ROUND(AVG(pontuacao), 2) AS media_pessoal
  FROM com_media_posicao
 GROUP BY id_atleta, apelido, posicao
HAVING BOOL_AND(pontuacao > media_posicao_rodada)
 ORDER BY rodadas_jogadas DESC, media_pessoal DESC, apelido ASC;

------------
--- (i) ---
------------
WITH variacao_por_rodada AS (
    SELECT t.id_tecnico,
           t.apelido,
           t.nome_time,
           r.numero AS num_rodada,
           COALESCE(
               ROUND(SUM(COALESCE(ar.preco, ea.preco_pago) - ea.preco_pago), 2),
               0.00
           ) AS variacao_rodada
      FROM tecnico t
     CROSS JOIN rodada r
      LEFT JOIN escalacao e
        ON e.id_tecnico = t.id_tecnico
       AND e.num_rodada = r.numero
       AND e.status = 'confirmada'
      LEFT JOIN escalacao_atleta ea
        ON ea.id_tecnico = e.id_tecnico
       AND ea.num_rodada = e.num_rodada
      LEFT JOIN atleta_rodada ar
        ON ar.id_atleta  = ea.id_atleta
       AND ar.num_rodada = ea.num_rodada
     WHERE t.id_tecnico = 1
       AND r.estado = 'consolidada'
     GROUP BY t.id_tecnico, t.apelido, t.nome_time, r.numero
),
evolucao AS (
    SELECT id_tecnico,
           apelido,
           nome_time,
           num_rodada,
           variacao_rodada,
           ROUND(
               100.00 + SUM(variacao_rodada) OVER (
                   ORDER BY num_rodada ASC
                   ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
               ),
               2
           ) AS patrimonio_rodada
      FROM variacao_por_rodada
)
SELECT id_tecnico,
       apelido AS tecnico,
       nome_time,
       num_rodada,
       LAG(patrimonio_rodada, 1, 100.00) OVER (ORDER BY num_rodada ASC) AS patrimonio_anterior,
       patrimonio_rodada,
       variacao_rodada
  FROM evolucao
 ORDER BY num_rodada ASC;

------------
--- (j) ---
------------
WITH pontos_confirmados AS (
    SELECT e.id_tecnico,
           SUM(fn_pontuacao_escalacao(e.id_tecnico, e.num_rodada)) AS pontuacao_acumulada
      FROM escalacao e
      JOIN rodada r ON r.numero = e.num_rodada
     WHERE e.status = 'confirmada'
       AND r.estado = 'consolidada'
     GROUP BY e.id_tecnico
),
pontuacao_todos_tecnicos AS (
    SELECT t.id_tecnico,
           COALESCE(pc.pontuacao_acumulada, 0.00) AS pontuacao_acumulada
      FROM tecnico t
      LEFT JOIN pontos_confirmados pc ON pc.id_tecnico = t.id_tecnico
),
media_geral AS (
    SELECT COALESCE(AVG(pontuacao_acumulada), 0.00) AS media_sistema
      FROM pontuacao_todos_tecnicos
)
SELECT vr.id_liga,
       vr.nome_liga,
       COUNT(*) AS qtd_participantes,
       ROUND(AVG(vr.pontuacao_acumulada), 2) AS media_liga,
       ROUND(mg.media_sistema, 2) AS media_geral_sistema
  FROM vw_ranking vr
 CROSS JOIN media_geral mg
 GROUP BY vr.id_liga, vr.nome_liga, mg.media_sistema
HAVING COUNT(*) >= 3
   AND AVG(vr.pontuacao_acumulada) > mg.media_sistema
 ORDER BY media_liga DESC, vr.nome_liga ASC;

------------
--- (k) ---
------------
WITH elegiveis AS (
    SELECT p.id_posicao,
           p.nome AS posicao,
           a.id_atleta,
           a.apelido,
           c.nome AS clube,
           ar.preco AS preco_rodada,
           fn_pontuacao_atleta(ar.id_atleta, ar.num_rodada) AS pontuacao
      FROM atleta_rodada ar
      JOIN rodada r ON r.numero = ar.num_rodada
      JOIN atleta a ON a.id_atleta = ar.id_atleta
      JOIN posicao p ON p.id_posicao = a.id_posicao
      JOIN clube c ON c.id_clube = ar.id_clube
     WHERE ar.num_rodada = 1
       AND r.estado = 'consolidada'
       AND ar.preco <= 12.00
       AND (ar.entrou_em_campo = TRUE OR p.abreviacao = 'tec')
),
selecao AS (
    SELECT id_posicao,
           posicao,
           id_atleta,
           apelido,
           clube,
           preco_rodada,
           pontuacao,
           ROW_NUMBER() OVER (
               PARTITION BY id_posicao
               ORDER BY pontuacao DESC,
                        preco_rodada ASC,
                        apelido ASC
           ) AS rn
      FROM elegiveis
)
SELECT posicao,
       id_atleta,
       apelido,
       clube,
       preco_rodada,
       pontuacao,
       ROUND(SUM(preco_rodada) OVER (), 2) AS custo_total_time,
       ROUND(SUM(pontuacao) OVER (), 2) AS pontuacao_total_time
  FROM selecao
 WHERE rn = 1
 ORDER BY id_posicao;