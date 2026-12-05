# Graph Databases (CBDE — Theory slides 11)

> Converted from `11-GraphDatabases.pdf`. Slides whose content is only a figure are marked with *[Figure]* and a short note; the image itself is not included.

---

## Context: the complexity of Big Data management (slide 2)

*[Figure]* Diagram placing data models (relational, key-value, document-oriented, **graphs**, streams, embeddings) against system architecture topics (databases, vector indexing, relational, column-oriented, distributed, IOQA, high-dimensional…).

---

# Part 1 — The Graph Data Model

*Graphs from the data management point of view.*

## Graph databases in a nutshell (slide 4)

- **Occurrence-oriented**
  - May contain millions of instances → Big Data!
- A form of **schemaless** database
  - No explicit database schema.
  - Data (and its relationships) may quickly vary.
- **Objects and relationships are first-class citizens**
  - An object *o* relates (through a relationship *r*) to another object *o'*.
  - Both objects and relationships may contain properties.
- Built on top of **graph theory**
  - Euler (18th century).
  - More natural and intuitive than the relational model.

## Notation (I) (slide 5)

- A graph **G** is a set of nodes and edges: **G(N, E)**.
- **N** — nodes (vertices): n1, n2, … nm.
- **E** — edges, represented as pairs of nodes: (n1, n2).
  - An edge is drawn as a line between n1 and n2.
  - An edge is **incident** to n1 and n2; n1 and n2 are **adjacent**.
  - **Directed** edges have a direction: from n1 to n2.
  - An edge is **multiple** if another edge relates exactly the same nodes.
  - A **hyperedge** is an edge incident to more than 2 nodes.
- **Simple graph**: no multiple edges.
- **Multigraph**: at least one multiple edge.
- **Hypergraph**: allows hyperedges.

## Notation (II) (slide 6)

- **Size** of a graph: number of edges.
- **Degree** of a node: number of incident edges.
  - The degree denotes the node adjacency.
  - The **neighbourhood** of a node: all its adjacent nodes.
- **Out-degree**: number of edges leaving the node.
  - **Sink node**: out-degree 0.
- **In-degree**: number of incoming edges.
  - **Source node**: in-degree 0.
- Special kinds of graphs:
  - **Clique**: every node is adjacent to every other node.
  - **Tree**: a connected acyclic simple graph.

## The Property Graph Data Model (slide 7)

- Two main constructs: **nodes** and **edges**.
  - Nodes represent entities.
  - Edges relate pairs of nodes and may represent different types of relationships.
- Nodes and edges may be **labeled**,
  - and may have a set of **properties** (key-value attributes)\*.
- Further assumptions:
  - Edges are **directed**.
  - **Multigraphs are allowed.**

\* In some definitions edges are not allowed to have attributes.

## Example of graph database (slide 8)

*[Figure]* Example property graph based on the MovieLens dataset (http://grouplens.org/datasets/movielens/): users, movies, directors, ratings, etc.

## Activity: querying graph databases (slides 9–10)

Objective: understand the main differences with an RDBMS.

- *What movies did Lewis Gilbert direct?* How would an RDBMS perform this query?
- *What movies received a higher rating from the audience?* How would an RDBMS perform this query?

## Activity: the graph data model (slide 11)

1. (5') With a teammate:
   - Think of a couple of queries that naturally suit the graph data model.
   - Think of a couple of queries that do not suit it so nicely.
2. (5') Think tank: what kind of queries are graph databases meant for?

## Graph DBs keystone: traversal navigation (slide 12)

- **Graph traversal pattern**: "the ability to rapidly traverse structures to an arbitrary depth (e.g., tree structures, cyclic structures) and with an arbitrary path description (e.g. friends that work together)" — Marko Rodriguez.
- Totally opposite to **set theory** (on which relational databases are based): there, sets of elements are operated on with relational algebra.

## Traversing data in an RDBMS (slide 13)

In relational theory, traversing is equivalent to **joining** data (schema level) and **selecting** data (by value):

```sql
SELECT *
FROM users u, orders o, oder_items oi, items i
WHERE u.user = 'Alice'
  AND u.user = o.userId
  AND o.order = oi.orderId
  AND oi.itemId = i.id
```

Cardinalities:

| Table | Rows |
|---|---|
| Users | 5,000,000 |
| Orders | 1,000,000,000 |
| OrderItems | 3,000,000,000 |
| Items | 35,000 |

**Query cost?!** (joins over huge tables)

## Traversing data in a graph database (slide 14)

*[Figure]* The same data as a graph: User → Order → Item (the OrderItems table disappears and becomes edges).

Cardinalities: User 5,000,000 · Orders 1,000,000,000 · Item 35,000.

**Query cost: O(N)**, where N is the number of edges actually traversed from Alice, not the size of the tables.

## Graph DBs vs relational DBs: experiment (slide 15)

Experiment: find friends-of-friends in a social network up to depth 5, with 1,000,000 people and about 50 friends each.

*[Figure: results table]* As the depth grows, RDBMS execution time explodes (at depth 4–5 it doesn't finish in reasonable time), while the graph database stays roughly constant or low.

Source: *Neo4j in Action*, Jonas Partner, Aleksa Vukotic, Nicki Watt. MEAP, 2012.

---

# Part 2 — Graph Operations

*Refreshing some basics on graphs.*

## Graph operations (slide 17)

- **Content-based queries**: the *value* matters.
  - Get a node, get the value of a node/edge attribute, etc.
  - Typical case: **summarization queries (aggregations)**.
- **Topological queries**: only the graph **topology (shape)** matters.
  - Many business problems (fraud detection, trend prediction, product recommendation, network routing, route optimization) are solved with graph algorithms that explore the topology.
    - Betweenness centrality in a social network → detect influential people or groups for a marketing campaign.
    - Telecom operator: detect central nodes to optimize routing and load balancing.
- **Hybrid approaches**.

## Topological queries (I) (slide 18)

- **Adjacency queries**
  - Basic node/edge adjacency.
  - K-neighbourhood of a node.
  - **Linear cost** in the number of edges explored.
  - Example: return all the friends of a person.
- **Reachability queries** (formalized as a traversal)
  - Fixed-length paths (fixed number of edges and nodes).
  - Regular simple paths (restrictions as regular expressions); hybrid if the restriction is on content.
  - Shortest path.
  - Cost depends on the kind of reachability: **from linear to NP-complete**.
  - Example: friend-of-a-friend.

## Topological queries (II) (slide 19)

- **Pattern matching queries** (formalized as the graph isomorphism problem)
  - Hard to compute; in general **NP-complete**.
  - Example: customers with at least 2 orders sharing some item.
- **Graph metrics**
  - Graph/node order, min/max degree, diameter, density, closeness/betweenness of a node, PageRank, etc.
  - Cost depends on the metric.
  - Example: find the most accessible locations in a transportation network (closeness).

## Activity: modeling in graph DBs (slide 20)

Objective: learn how to model graphs.

- (5') **Model the TPC-H database as a graph.**
- (5') Discussion.

Reference query (it is Query 3 of the lab):

```sql
SELECT l_orderkey,
       sum(l_extendedprice*(1-l_discount)) as revenue,
       o_orderdate, o_shippriority
FROM customer, orders, lineitem
WHERE c_mktsegment = '[SEGMENT]'
  AND c_custkey = o_custkey
  AND l_orderkey = o_orderkey
  AND o_orderdate < '[DATE]'
  AND l_shipdate > '[DATE]'
GROUP BY l_orderkey, o_orderdate, o_shippriority
ORDER BY revenue desc, o_orderdate;
```

---

# Part 3 — Internals of Graph Databases

## Implementation of graphs (slides 22–23)

*[Figure]* Ways to physically represent a graph. Baseline: **adjacency matrix** (an N × N matrix with 1 where an edge exists; wastes a lot of space on sparse graphs).

## Incidence lists — Neo4j (slide 24)

- Implemented with **linked lists**.
- **One physical file stores all nodes** (in memory, or partly cached).
- **Fixed-size records: 15 bytes** → **O(1) lookup** (the position of node *id* is `id × 15`).
- Node record layout:
  - Byte 1: metadata (e.g., in-use flag).
  - Bytes 2–5: id of the **first relationship**.
  - Bytes 6–9: id of the **first property**.
  - Bytes 10–14: labels.
  - Byte 15: extra information.

## Linked lists — Neo4j (slide 25)

- Two more files: **relationship file** and **property file**.
  - Both have fixed-size records.
  - Cache with an LRU policy (the slide says "Least Frequently Used (LRU)").
- Relationship record contains: metadata, id of start node, id of end node, id of relationship type, ids of the **previous and next relationship** of the start node and of the end node (doubly linked lists per node), id of the first property.

→ Following an edge means jumping between pointers (**index-free adjacency**): it doesn't need an index or a join.

## Other aspects: distribution (slide 26)

- Graph databases, by nature, **do not distribute well** (you need to identify graph components to partition them).
- Few distributed graph databases:
  - **Titan** (Cassandra / HBase): discontinued.
  - **GraphX** (Pregel on Spark; a processing engine, not a DB): discontinued.
  - **TigerGraph**: natively distributed, commercial.
  - **JanusGraph** (formerly Titan): distribution via Cassandra/HBase, suboptimal execution.
  - **NebulaGraph**: natively distributed, open source.
- Graph processing engines on top of column-oriented databases:
  - **Vertexica** (on Vertica), research project: http://people.csail.mit.edu/alekh/vertexica.html
  - **SynopSys** (on SAP HANA), now SAP HANA Graph: http://event.cwi.nl/grades2013/16-Rudolf.pdf

## Common interfaces for graph DBs (slide 27)

- **Apache TinkerPop**: interfaces for the property graph data model. Technology stack:
  - **Blueprints**: generic graph API.
  - **Gremlin**: graph traversal language (procedural).
  - **Frames**: object-to-graph mapper.
  - **Furnace**: graph algorithms package.
  - **Pipes**: data flow framework.
  - **Rexster**: graph server.
- TinkerPop-compliant DBs: Neo4j, Sparksee, JanusGraph, others (https://tinkerpop.apache.org/).
- TinkerPop enables **storage-agnostic** applications for graph databases.

## GQL (slide 28)

- **Graph Query Language**: a standard query language for graphs, finally! — https://www.gqlstandards.org/

---

# Part 4 — Neo4j

*An example of graph database.*

## Neo4j data model (slide 30)

- It is a graph!
  - **Nodes** represent entities.
  - **Relationships** represent the semantic connection between entities.
  - **Node properties** represent entity attributes plus metadata (timestamps, version numbers, …).
  - **Relationship properties** represent connection attributes plus metadata.
- **Unique constraints** (≈ primary keys) can be asserted:

  ```cypher
  CREATE CONSTRAINT ON (book:Book) ASSERT book.isbn IS UNIQUE
  ```

  (Old syntax. In Neo4j 5+: `CREATE CONSTRAINT FOR (b:Book) REQUIRE b.isbn IS UNIQUE`.)
  - This also adds an **index** on that property for all nodes with that label.

## Neo4j: querying (slide 31)

- The **Traversal Framework** (from any Neo4j API), procedural.
- **Cypher**
  - High-level, **declarative** language; both DDL and DML.
    - Opposite idea to Gremlin.
    - It has a **query optimizer**.
  - Internally it uses the traversal framework.
  - Can be used from the shell.
  - Clauses:
    - `CREATE`: creates nodes and relationships.
    - `DELETE`: removes nodes, relationships and properties.
    - `SET`: sets property values.
    - `MATCH`: the graph pattern to find.
    - `WHERE`: filtering criteria.
    - `RETURN`: what to return.
    - `WITH`: splits a query into multiple chained parts.
    - `FOREACH`: performs updates once per element in a list.
  - Docs: https://neo4j.com/docs/cypher-manual · https://neo4j.com/docs/cypher-refcard

## Cypher: pattern syntax (slide 32)

Example: `(Dan:Person {name:"Dan", profession:"Architect"}) -[:FRIEND]-> (Ann:Person {name:"Ann", profession:"Soft. Develop."})`

```cypher
MATCH (:Person {name:"Dan"})-[:FRIEND]->(:Person {name:"Ann"})
```

- `( )` → node, `-[ ]->` → relationship (with direction).
- `:Person` → **label**, `{name:"Dan"}` → **property**.

## Cypher (slide 33)

*[Figure]* Visual summary of Cypher syntax.

## Cypher: main clauses (slide 34)

- **MATCH**: specifies the patterns Neo4j will search for in the database.
- **WHERE**: adds constraints to the patterns in a MATCH, or filters the results of a WITH.
- **RETURN**: defines what to include in the result set.
- **WITH**: chains query parts together, piping the results of one as starting points or criteria for the next.

Docs: https://neo4j.com/docs/cypher-manual/current/clauses/

## Cypher: examples (slides 35–36)

```cypher
MATCH (n) RETURN n;
```
Returns all the nodes in the graph.

```cypher
MATCH (n:T) RETURN n;
```
Returns all nodes with label `T`.

```cypher
MATCH (n) RETURN n.p;
```
Returns property `p` of all nodes.

```cypher
MATCH (n)-[r:R1|R2]->(m) RETURN n, m;
```
Returns all pairs (n, m) with a relationship of type `R1` or `R2` from n to m.

```cypher
MATCH (n)-[r]->() RETURN n, count(*);
```
Returns, for each node n, the number of nodes it is related to (outgoing).

```cypher
MATCH (n) RETURN n.name, count(*);
```
Groups nodes by `name` and returns the count (**implicit grouping**: non-aggregated columns in `RETURN` act as the GROUP BY).

```cypher
MATCH (david {name: 'David'})--(otherPerson)-->()
WITH otherPerson, count(*) AS foaf
WHERE foaf > 1
RETURN otherPerson.name
```
Returns the names of the people connected to David that have more than one outgoing relationship.

Aggregates: https://neo4j.com/docs/cypher-manual/current/functions/aggregating

---

## Summary (slide 37)

- A graph database is a database:
  - Schema-less, instance-oriented.
  - Two kinds of constructs: nodes and edges.
- **Graph databases do not scale well**:
  - With no schema, edges are implemented as pointers, so they are affected by data distribution.
  - Algorithms are needed to fragment graphs and distribute them.
- Many graph databases, but **Neo4j is the most popular** (https://neo4j.com/):
  - Declarative language (**Cypher**), very interesting!
  - **Traversal Framework**, procedural.
  - **Graph Data Science Library**, graph algorithms.
- Graph databases are the de-facto standard for **Linked Data**, and increasingly popular for Open Data.

## Bibliography (slide 38)

- Ian Robinson et al. *Graph Databases*. O'Reilly, 2013. http://graphdatabases.com/
- http://linkeddata.org/
- Resource Description Framework (RDF). W3C Recommendation. http://www.w3.org/TR/rdf-concepts/
- OWL 2 Web Ontology Language (OWL). W3C Recommendation. http://www.w3.org/TR/owl2-overview/
