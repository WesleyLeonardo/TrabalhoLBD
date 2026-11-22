# TrabalhoLBD
Repositório para o trabalho de LBD
## Integrantes
    Natan Alves Teodoro da Silva    RGA: >@natanlves
    Wesley Leonardo da Silva        RGA: @WesleyLeonardo

## Vídeo
    Link: 
    [https://drive.google.com/file/d/1iJltL0QS6Ukn1NctbTUoE2dYey8xRo0f/view?usp=sharing](https://drive.google.com/file/d/1iJltL0QS6Ukn1NctbTUoE2dYey8xRo0f/view?usp=sharing)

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

### 1. `01-ddl.sql`

Linux:

```bash
docker exec -i pg-lbd psql -U lbd -d lbd < sql/01-ddl.sql

```

Windows (PowerShell):

```powershell
Get-Content .\sql\01-ddl.sql | docker exec -i pg-lbd psql -U lbd -d lbd

```

### 2. `02-dados.sql`

Linux:

```bash
docker exec -i pg-lbd psql -U lbd -d lbd < sql/02-dados.sql

```

Windows (PowerShell):

```powershell
Get-Content .\sql\02-dados.sql | docker exec -i pg-lbd psql -U lbd -d lbd

```

### 3. `CargaDados.py` *(pode escolher a quantidade de rodadas. Padrão: 1 a 30)*

Linux:

```bash
python3 carga/CargaDados.py --rodada-inicio 1 --rodada-fim 20

```

Windows (PowerShell):

```powershell
python .\carga\CargaDados.py --rodada-inicio 1 --rodada-fim 20

```

### 4. `03-programacao.sql`

Linux:

```bash
docker exec -i pg-lbd psql -U lbd -d lbd < sql/03-programacao.sql

```

Windows (PowerShell):

```powershell
Get-Content .\sql\03-programacao.sql | docker exec -i pg-lbd psql -U lbd -d lbd

```

### 5. `04-consultas.sql` *(visões e demais consultas encontram-se nesse arquivo)*

Linux:

```bash
docker exec -i pg-lbd psql -U lbd -d lbd <  sql/04-consultas.sql

```

Windows (PowerShell):

```powershell
Get-Content .\sql\04-consultas.sql | docker exec -i pg-lbd psql -U lbd -d lbd

```

### 6. `app.py`

Linux:

```bash
python3 app/app.py

```

Windows (PowerShell):

```powershell
python .\app\app.py

```