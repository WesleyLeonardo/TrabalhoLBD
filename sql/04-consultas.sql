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
SELECT r.numero                       AS rodada_aberta,
       a.id_atleta,
       a.apelido,
       c.nome                         AS clube,
       c.abreviacao                   AS clube_abreviacao,
       p.nome                         AS posicao,
       p.abreviacao                   AS posicao_abreviacao,
       s.nome                         AS situacao,
       a.preco_atual,
       COALESCE(m.media, 0.00)        AS media,
       u.pontuacao_ultima_rodada
  FROM rodada r
 CROSS JOIN atleta a
  JOIN clube    c ON c.id_clube    = a.id_clube_atual
  JOIN posicao  p ON p.id_posicao  = a.id_posicao
  JOIN situacao s ON s.id_situacao = a.id_situacao
  LEFT JOIN medias         m ON m.id_atleta = a.id_atleta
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
       l.nome                           AS nome_liga,
       pt.id_tecnico,
       pt.apelido                       AS tecnico,
       pt.nome_time,
       ROUND(pt.pontuacao_acumulada, 2) AS pontuacao_acumulada,
       RANK() OVER (
           PARTITION BY l.id_liga
           ORDER BY pt.pontuacao_acumulada DESC
       )                                AS posicao
  FROM liga l
  JOIN liga_participacao     lp ON lp.id_liga    = l.id_liga
  JOIN pontuacao_por_tecnico pt ON pt.id_tecnico = lp.id_tecnico;

-- Consulta de verificação
SELECT *
  FROM vw_ranking
 ORDER BY id_liga, posicao, tecnico;

 ------------
--- (c) ---
------------
WITH desempenho AS (
    SELECT a.id_atleta,
           a.apelido,
           COALESCE(c.nome, 'Sem clube') AS clube,
           p.id_posicao,
           p.nome                        AS posicao,
           a.preco_atual,
           COUNT(*)                      AS rodadas_jogadas,
           AVG(fn_pontuacao_atleta(ar.id_atleta, ar.num_rodada)) AS media_pontos
      FROM atleta_rodada ar
      JOIN rodada  r ON r.numero     = ar.num_rodada
      JOIN atleta  a ON a.id_atleta  = ar.id_atleta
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
           ROUND(media_pontos, 2)                    AS media_pontos,
           preco_atual,
           ROUND(media_pontos / preco_atual, 4)      AS custo_beneficio,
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


 