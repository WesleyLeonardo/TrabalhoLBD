SET search_path TO trabalholbd, public;

BEGIN;
INSERT INTO tipo_scout (sigla, descricao, valor_pontos)
VALUES
    ('G',  'Gol',                                 8.00),
    ('A',  'Assistência',                         5.00),
    ('FT', 'Finalização na trave',                3.00),
    ('FD', 'Finalização defendida pelo goleiro',  1.20),
    ('FF', 'Finalização para fora',               0.80),
    ('FS', 'Falta sofrida',                       0.50),
    ('PS', 'Pênalti sofrido',                     1.00),
    ('DS', 'Desarme',                             1.50),
    ('SG', 'Jogo sem sofrer gol',                 5.00),
    ('DE', 'Defesa',                              1.30),
    ('DP', 'Defesa de pênalti',                   7.00),
    ('GS', 'Gol sofrido',                        -1.00),
    ('FC', 'Falta cometida',                     -0.30),
    ('I',  'Impedimento',                        -0.10),
    ('CA', 'Cartão amarelo',                     -1.00),
    ('CV', 'Cartão vermelho',                    -3.00),
    ('GC', 'Gol contra',                         -3.00),
    ('PC', 'Pênalti cometido',                   -1.00),
    ('PP', 'Pênalti perdido',                    -4.00)
ON CONFLICT (sigla) DO UPDATE
   SET descricao    = EXCLUDED.descricao,
       valor_pontos = EXCLUDED.valor_pontos;

INSERT INTO scout_posicao (sigla_scout, id_posicao)
SELECT ts.sigla, p.id_posicao
  FROM tipo_scout ts
  JOIN posicao p
    ON (
         (ts.sigla IN ('DE', 'DP', 'GS') AND p.abreviacao = 'gol')
      OR (ts.sigla = 'SG' AND p.abreviacao IN ('gol', 'lat', 'zag'))
      OR (ts.sigla NOT IN ('DE', 'DP', 'GS', 'SG')
          AND p.abreviacao IN ('gol', 'lat', 'zag', 'mei', 'ata'))
    )
ON CONFLICT (sigla_scout, id_posicao) DO NOTHING;