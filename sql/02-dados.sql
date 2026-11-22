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

INSERT INTO tecnico (nome, email, apelido, nome_time, patrimonio)
VALUES
    ('Wesley',   'wesley.leonardo@email.com',   'Wesley', 'Wesley Futebol Clube',         100.00),
    ('Natan',  'natan.alves@email.com',   'Natan',     'Natan Futebol Clube',             100.00),
	
	--utilizado IA para gerar alguns dados aleatórios

    ('Carlos Eduardo Silva', 'carlos.silva@email.com', 'Carlão', 'Atlético Horizonte', 100.00),
	('Mariana Costa Oliveira', 'mariana.oliveira@email.com', 'Mari', 'Estrela do Norte FC', 100.00),
	('Roberto Almeida Santos', 'roberto.santos@email.com', 'Betão', 'União da Serra', 100.00),
	('Fernanda Lima Souza', 'fernanda.souza@email.com', 'Fê', 'Real Vila Nova', 100.00),
	('Lucas Pereira Mendes', 'lucas.mendes@email.com', 'Lukinha', 'Esporte Clube Guarani', 100.00),
	('Juliana Martins Rocha', 'juliana.rocha@email.com', 'Juju', 'Vanguarda Atlético', 100.00),
	('Ricardo Ferreira Gomes', 'ricardo.gomes@email.com', 'Ricardinho', 'Cruzeiro do Sul FC', 100.00),
	('Patrícia Alves Ribeiro', 'patricia.ribeiro@email.com', 'Pati', 'Independente City', 100.00),
	('Marcos Vinícius Dias', 'marcos.dias@email.com', 'Marcão', 'Ferroviário Unido', 100.00),
	('Camila Barbosa Castro', 'camila.castro@email.com', 'Cami', 'Juventude Olímpica', 100.00)
ON CONFLICT (email) DO NOTHING;

INSERT INTO liga (nome, descricao, codigo_convite, limite_participantes, publica, id_dono)
SELECT v.nome, v.descricao, v.codigo_convite, v.limite_participantes, v.publica, t.id_tecnico
  FROM (
      VALUES
          ('Liga Pública 1', 'Liga Pública número 1', 'LIGA1', 50, TRUE, 'wesley.leonardo@email.com'),
          ('Liga Pública 2', 'Liga Pública número 2', 'LIGA2', 25, TRUE, 'natan.alves@email.com'),
          ('Liga Privada', 'Liga privada. acesso somente via código de convite.','LIGA3', 10, FALSE, 'carlos.silva@email.com')
  ) AS v(nome, descricao, codigo_convite, limite_participantes, publica, email_dono)
  JOIN tecnico t ON t.email = v.email_dono
ON CONFLICT (codigo_convite) DO NOTHING;

INSERT INTO liga_participacao (id_tecnico, id_liga, data_entrada)
SELECT t.id_tecnico, l.id_liga, v.data_entrada
  FROM (
      VALUES
          -- Liga Pública 1
          ('wesley.leonardo@email.com',   'LIGA1', TIMESTAMPTZ '2026-11-11 00:00:00-04'),
          ('carlos.silva@email.com',   'LIGA1', TIMESTAMPTZ '2026-11-11 10:15:00-04'),
          ('mariana.oliveira@email.com', 'LIGA1', TIMESTAMPTZ '2026-11-11 10:30:00-04'),
          ('roberto.santos@email.com',    'LIGA1', TIMESTAMPTZ '2026-11-11 11:00:00-04'),
          ('fernanda.souza@email.com',   'LIGA1', TIMESTAMPTZ '2026-11-11 11:20:00-04'),
          ('lucas.mendes@email.com',  'LIGA1', TIMESTAMPTZ '2026-11-11 12:00:00-04'),
          ('juliana.rocha@email.com', 'LIGA1', TIMESTAMPTZ '2026-11-11 14:10:00-04'),
          ('ricardo.gomes@email.com', 'LIGA1', TIMESTAMPTZ '2026-11-11 15:45:00-04'),

          -- Liga Pública 2
          ('natan.alves@email.com',   'LIGA2',  TIMESTAMPTZ '2026-11-12 09:00:00-04'),
          ('patricia.ribeiro@email.com',   'LIGA2',  TIMESTAMPTZ '2026-11-12 09:20:00-04'),
          ('marcos.dias@email.com',    'LIGA2',  TIMESTAMPTZ '2026-11-12 10:05:00-04'),
          ('camila.castro@email.com',  'LIGA2',  TIMESTAMPTZ '2026-11-12 11:30:00-04'),
          ('carlos.silva@email.com', 'LIGA2',  TIMESTAMPTZ '2026-11-12 13:15:00-04'),
        
          -- Liga Privada
          ('carlos.silva@email.com', 'LIGA3', TIMESTAMPTZ '2026-11-13 08:30:00-04'),
          ('wesley.leonardo@email.com',   'LIGA3', TIMESTAMPTZ '2026-11-13 08:45:00-04'),
          ('natan.alves@email.com',   'LIGA3', TIMESTAMPTZ '2026-11-13 09:10:00-04'),
          ('camila.castro@email.com', 'LIGA3', TIMESTAMPTZ '2026-11-13 09:50:00-04'),
		  ('juliana.rocha@email.com', 'LIGA3', TIMESTAMPTZ '2026-11-13 09:50:00-04')
  ) AS v(email_tecnico, codigo_liga, data_entrada)
  JOIN tecnico t ON t.email = v.email_tecnico
  JOIN liga l    ON l.codigo_convite = v.codigo_liga
ON CONFLICT (id_tecnico, id_liga) DO NOTHING;

COMMIT;