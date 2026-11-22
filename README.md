# TrabalhoLBD
Repositório para o trabalho de LBD
## Integrantes
    Natan Alves Teodoro da Silva    RGA: >@natanlves
    Wesley Leonardo da Silva        RGA: @WesleyLeonardo

## Vídeo
    Link:

## Pré-requisitos

Instalar:
```bash
pip install requests psycopg2-binary
```

## Como Subir o Banco de Dados

```bash
docker run -d --name pg-lbd -e POSTGRES_USER=lbd -e POSTGRES_PASSWORD=lbd -e POSTGRES_DB=lbd -p 5432:5432 postgres:18
```

## Ordem e Execução dos Scripts

1. 01-ddl.sql
```bash
docker exec -i pg-lbd psql -U lbd -d lbd < 01-ddl.sql
```

2. 02-dados.sql
```bash
docker exec -i pg-lbd psql -U lbd -d lbd < 02-dados.sql
```

3. CargaDados.sql ()
```bash
python CargaDados.py
```
    Use ./CargaDados.py, no Windows.

4. 03-programacao.sql
```bash
docker exec -i pg-lbd psql -U lbd -d lbd < 03-programacao.sql
```

5. 04-consultas.sql (Consultas sem visão, encontram-se nesse arquivo.)
```bash
docker exec -i pg-lbd psql -U lbd -d lbd < 04-consultas.sql
```

6. app.py
```bash
python app.py
``` 
    Use ./app.py, no Windows.

