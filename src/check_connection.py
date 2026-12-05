"""Smoke test: connects to Neo4j, prints its version and does a create/read/delete round trip."""
from config import NEO4J_URI, get_driver


def main() -> None:
    with get_driver() as driver:
        driver.verify_connectivity()
        info = driver.execute_query(
            "CALL dbms.components() YIELD name, versions, edition "
            "RETURN name, versions[0] AS version, edition"
        ).records[0]
        print(f"Connected to {NEO4J_URI}: {info['name']} {info['version']} ({info['edition']})")

        driver.execute_query(
            "CREATE (:SmokeTest {id: 1})-[:LINKS_TO]->(:SmokeTest {id: 2})"
        )
        n = driver.execute_query(
            "MATCH (a:SmokeTest)-[:LINKS_TO]->(b:SmokeTest) RETURN count(*) AS n"
        ).records[0]["n"]
        driver.execute_query("MATCH (s:SmokeTest) DETACH DELETE s")
        print(f"Round trip OK (matched {n} edge, cleaned up)")


if __name__ == "__main__":
    main()
