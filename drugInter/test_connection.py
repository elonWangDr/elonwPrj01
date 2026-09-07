from neo4j import GraphDatabase

URI = "bolt://localhost:7687"
USERNAME = "neo4j"
PASSWORD = "1"
DATABASE = "neo4j"

with GraphDatabase.driver(URI, auth=(USERNAME, PASSWORD)) as driver:
    with driver.session(database=DATABASE) as session:
        row = session.run("RETURN 1 AS ok").single()
        print(f"connection_ok={row['ok']}")

        cnt = session.run("MATCH (n:DrugInterference) RETURN count(n) AS c").single()["c"]
        print(f"drug_interference_nodes={cnt}")

