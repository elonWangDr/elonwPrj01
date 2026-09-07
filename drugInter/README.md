# Neo4j -> FDA Excel Export

This folder exports `DrugInterference` knowledge graph data from Neo4j into a fixed-column template Excel file `FDA数据.xlsx`.

## Files

- `export_fda_from_neo4j.py`: main exporter
- `test_connection.py`: quick connection/data smoke test
- `stats_dashboard.py`: export statistics dashboard (UI + CLI)
- `requirements.txt`: python dependencies
- `FDA数据.xlsx`: template with fixed columns (header row)

## Quick Start

1. Install dependencies.
2. Run connection smoke test.
3. Export data into a new Excel file.

## Commands

```powershell
python -m pip install -r .\requirements.txt
python .\test_connection.py
python .\export_fda_from_neo4j.py --uri bolt://localhost:7687 --username neo4j --password 1 --database neo4j --template FDA数据.xlsx --output FDA数据_导出结果.xlsx
```

## Statistics Page

The page now includes:

- distribution modules (knowledge source / drug / test item)
- integrity checks (row coverage, six-attribute empty consistency, etc.)
- one-click report export (`xlsx` and `csv`)

Run once in terminal (CLI mode):

```powershell
python .\stats_dashboard.py --no-ui --uri bolt://localhost:7687 --username neo4j --password 1 --database neo4j --export FDA数据_导出结果.xlsx
```

Run web page (Streamlit):

```powershell
streamlit run .\stats_dashboard.py
```

## Notes

- The exporter keeps the template column order exactly.
- Multi-value graph fields are joined by `；`.
- Object relations default to `rel_type='role'`.
- If template headers differ from expected aliases, unmatched fields are left blank and listed in console output.

