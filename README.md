# TrabalhoLBD
Repositório para o trabalho de Laboratório de Banco de Dados

## Integrantes
- **Natan Alves Teodoro da Silva** — [@natanlves](https://github.com/natanlves)
- **Wesley Leonardo da Silva** — [@WesleyLeonardo](https://github.com/WesleyLeonardo)

---

## Modelagem de Dados

- **[Mapeamento Relacional](docs/mapeamento.md)**

![Diagrama Entidade-Relacionamento (DER)](docs/der.png)

---

## Pré-requisitos

- **Docker** e **Docker Compose**
- **Python 3.10+**

Instalar dependências Python:

```bash
pip install requests psycopg2-binary
```

## Como Subir o Banco de Dados

```bash
docker compose up -d
```

## Ordem de Execução dos Scripts

### 1. `01-ddl.sql` *(estrutura, constraints e índices)*

Linux:

```bash
docker exec -i pg-lbd psql -U lbd -d lbd < sql/01-ddl.sql
```

Windows (PowerShell):

```powershell
Get-Content .\sql\01-ddl.sql | docker exec -i pg-lbd psql -U lbd -d lbd
```

### 2. `02-dados.sql` *(carga inicial de scouts, técnicos e ligas)*

Linux:

```bash
docker exec -i pg-lbd psql -U lbd -d lbd < sql/02-dados.sql
```

Windows (PowerShell):

```powershell
Get-Content .\sql\02-dados.sql | docker exec -i pg-lbd psql -U lbd -d lbd
```

### 3. `CargaDados.py` *(carga de clubes, atletas, partidas e scouts)*

*Por padrão utiliza os snapshots locais em `carga/cache_cartola/` (rodadas 1 a 15) para execução offline. Para consultar outras rodadas na API do Cartola, ajuste `--rodada-fim` ou utilize `--refresh`.*

Linux:

```bash
python3 carga/CargaDados.py --rodada-inicio 1 --rodada-fim 15
```

Windows (PowerShell):

```powershell
python .\carga\CargaDados.py --rodada-inicio 1 --rodada-fim 15
```

### 4. `03-programacao.sql` *(funções, triggers e procedures)*

Linux:

```bash
docker exec -i pg-lbd psql -U lbd -d lbd < sql/03-programacao.sql
```

Windows (PowerShell):

```powershell
Get-Content .\sql\03-programacao.sql | docker exec -i pg-lbd psql -U lbd -d lbd
```

### 5. `04-consultas.sql` *(views e consultas analíticas)*

Linux:

```bash
docker exec -i pg-lbd psql -U lbd -d lbd < sql/04-consultas.sql
```

Windows (PowerShell):

```powershell
Get-Content .\sql\04-consultas.sql | docker exec -i pg-lbd psql -U lbd -d lbd
```

### 6. `app.py` *(interface CLI interativa)*

Linux:

```bash
python3 app/app.py
```

Windows (PowerShell):

```powershell
python .\app\app.py
```