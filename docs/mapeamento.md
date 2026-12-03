## Mapeamento Relacional
TECNICO (<u>id_tecnico</u>, nome, email, apelido, data_cadastro, nome_time, patrimonio) --Fusão com TIME (1:1)<br>
CLUBE (<u>id_clube</u>, nome, abreviacao, url_escudo)<br>
POSICAO (<u>id_posicao</u>, nome, abreviacao)<br>
SITUACAO (<u>id_situacao</u>, nome)<br>
RODADA (<u>numero</u>, estado)<br>
ESQUEMA_TATICO (<u>id_esquema</u>, nome)<br>
TIPO_SCOUT (<u>sigla</u>, descricao, valor_pontos)<br>
LIGA (<u>id_liga</u>, nome, descricao, codigo_convite, limite_participantes, publica, id_dono)<br>
ATLETA (<u>id_atleta</u>, nome_completo, apelido, preco_atual, id_posicao, id_situacao, id_clube_atual)<br>
PARTIDA (<u>id_partida</u>, local, data, hora, placar_mandante, placar_visitante, valida, num_rodada, id_clube_mandante, id_clube_visitante) -- Atributos compostos decompostos em atributos atômicos no esquema relacional.<br>
ATLETA_RODADA (<u>id_atleta</u>, <u>num_rodada</u>, id_clube, preco, entrou_em_campo)<br>
ESCALACAO (<u>id_tecnico</u>, <u>num_rodada</u>, id_esquema, status, timestamp_confirmacao)<br>
LIGA_PARTICIPACAO (<u>id_tecnico</u>, <u>id_liga</u>, data_entrada)<br>
ESQUEMA_POSICAO (<u>id_esquema</u>, <u>id_posicao</u>, quantidade)<br>
ESCALACAO_ATLETA (<u>id_tecnico</u>, <u>num_rodada</u>, <u>id_atleta</u>, preco_pago, eh_capitao)<br>
SCOUT_POSICAO (<u>sigla_scout</u>, <u>id_posicao</u>)<br>
ESTATISTICA_SCOUT (<u>id_atleta</u>, <u>id_partida</u>, <u>sigla_scout</u>, quantidade)<br>
FK<sub>id_dono</sub>(LIGA) = PK (TECNICO)<br>
FK<sub>id_posicao</sub>(ATLETA) = PK (POSICAO)<br>
FK<sub>id_situacao</sub>(ATLETA) = PK (SITUACAO)<br>
FK<sub>id_clube_atual</sub>(ATLETA) = PK (CLUBE)<br>
FK<sub>num_rodada</sub>(PARTIDA) = PK (RODADA)<br>
FK<sub>id_clube_mandante</sub>(PARTIDA) = PK (CLUBE)<br>
FK<sub>id_clube_visitante</sub>(PARTIDA) = PK (CLUBE)<br>
FK<sub>id_atleta</sub>(ATLETA_RODADA) = PK (ATLETA)<br>
FK<sub>num_rodada</sub>(ATLETA_RODADA) = PK (RODADA)<br>
FK<sub>id_clube</sub>(ATLETA_RODADA) = PK (CLUBE)<br>
FK<sub>id_tecnico</sub>(ESCALACAO) = PK (TECNICO)<br>
FK<sub>num_rodada</sub>(ESCALACAO) = PK (RODADA)<br>
FK<sub>id_esquema</sub>(ESCALACAO) = PK (ESQUEMA_TATICO)<br>
FK<sub>id_tecnico</sub>(LIGA_PARTICIPACAO) = PK (TECNICO)<br>
FK<sub>id_liga</sub>(LIGA_PARTICIPACAO) = PK (LIGA)<br>
FK<sub>id_esquema</sub>(ESQUEMA_POSICAO) = PK (ESQUEMA_TATICO)<br>
FK<sub>id_posicao</sub>(ESQUEMA_POSICAO) = PK (POSICAO)<br>
FK<sub>id_tecnico, num_rodada</sub>(ESCALACAO_ATLETA) = PK (ESCALACAO)<br>
FK<sub>id_atleta</sub>(ESCALACAO_ATLETA) = PK (ATLETA)<br>
FK<sub>sigla_scout</sub>(SCOUT_POSICAO) = PK (TIPO_SCOUT)<br>
FK<sub>id_posicao</sub>(SCOUT_POSICAO) = PK (POSICAO)<br>
FK<sub>id_atleta</sub>(ESTATISTICA_SCOUT) = PK (ATLETA)<br>
FK<sub>id_partida</sub>(ESTATISTICA_SCOUT) = PK (PARTIDA)<br>
FK<sub>sigla_scout</sub>(ESTATISTICA_SCOUT) = PK (TIPO_SCOUT)