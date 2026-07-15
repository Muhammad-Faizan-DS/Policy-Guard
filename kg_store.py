"""Local Knowledge Graph Store using NetworkX.

Handles graph serialization, querying, traversal, and conflict detection.
"""

import os
import json
import networkx as nx
from typing import Dict, List, Tuple, Any, Optional

class KnowledgeGraphStore:
    def __init__(self, file_path: str = "knowledge_graph.json"):
        self.file_path = file_path
        self.graph = nx.MultiDiGraph()  # MultiDiGraph allows multiple relations between same nodes
        self.load()

    def load(self) -> None:
        """Load the graph from a JSON file if it exists."""
        if os.path.exists(self.file_path):
            try:
                with open(self.file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    # networkx's node_link_graph reads back the serialized MultiDiGraph
                    self.graph = nx.node_link_graph(data)
            except Exception as e:
                print(f"Error loading knowledge graph: {e}")
                self.graph = nx.MultiDiGraph()
        else:
            self.graph = nx.MultiDiGraph()

    def save(self) -> None:
        """Save the graph to a JSON file."""
        try:
            data = nx.node_link_data(self.graph)
            with open(self.file_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"Error saving knowledge graph: {e}")

    def clear(self) -> None:
        """Clear all nodes and edges from the graph."""
        self.graph.clear()
        self.save()

    def normalize_name(self, name: str) -> str:
        """Normalize node name to avoid duplicate nodes due to casing/whitespace."""
        return " ".join(name.strip().split()).title()

    def normalize_relation(self, relation: str) -> str:
        """Normalize relation label to uppercase."""
        return relation.strip().upper()

    def add_triplet(self, source: str, relation: str, target: str, metadata: Optional[Dict[str, Any]] = None) -> None:
        """Add a triplet (source, relation, target) to the graph."""
        src_norm = self.normalize_name(source)
        tgt_norm = self.normalize_name(target)
        rel_norm = self.normalize_relation(relation)

        if metadata is None:
            metadata = {}

        # Add node if not exists
        if not self.graph.has_node(src_norm):
            self.graph.add_node(src_norm, type="Entity")
        if not self.graph.has_node(tgt_norm):
            self.graph.add_node(tgt_norm, type="Entity")

        # Check if the exact edge already exists to prevent duplicate identical edges
        exists = False
        if self.graph.has_edge(src_norm, tgt_norm):
            for edge_key in self.graph[src_norm][tgt_norm]:
                edge_data = self.graph[src_norm][tgt_norm][edge_key]
                if edge_data.get("relation") == rel_norm:
                    exists = True
                    # Update metadata
                    edge_data.update(metadata)
                    break

        if not exists:
            self.graph.add_edge(src_norm, tgt_norm, relation=rel_norm, **metadata)

        self.save()

    def get_all_triplets(self) -> List[Tuple[str, str, str, Dict[str, Any]]]:
        """Get all triplets in the graph."""
        triplets = []
        for u, v, key, data in self.graph.edges(keys=True, data=True):
            triplets.append((u, data.get("relation", "RELATED_TO"), v, data))
        return triplets

    def get_stats(self) -> Dict[str, Any]:
        """Get basic statistics about the graph."""
        relations = [data.get("relation") for _, _, data in self.graph.edges(data=True)]
        rel_counts = {}
        for r in relations:
            if r:
                rel_counts[r] = rel_counts.get(r, 0) + 1

        return {
            "num_nodes": self.graph.number_of_nodes(),
            "num_edges": self.graph.number_of_edges(),
            "relations": rel_counts,
        }

    def query_neighborhood(self, entity: str, depth: int = 1) -> List[Tuple[str, str, str]]:
        """Query the neighborhood of an entity up to a certain depth."""
        entity_norm = self.normalize_name(entity)
        if not self.graph.has_node(entity_norm):
            return []

        # Find nodes within undirected distance of depth
        undirected = self.graph.to_undirected()
        subgraph_nodes = nx.single_source_shortest_path_length(undirected, entity_norm, cutoff=depth).keys()

        subgraph = self.graph.subgraph(subgraph_nodes)
        results = []
        for u, v, data in subgraph.edges(data=True):
            results.append((u, data.get("relation", "RELATED_TO"), v))
        return results

    def find_violations(self) -> List[Dict[str, Any]]:
        """Identify conflicts/violations in the knowledge graph.
        
        Scans for contradictory relationships between any pair of nodes.
        For example:
          - A REQUIRES B and A PROHIBITS B (or EXCLUDES, FORBIDS, PREVENTS)
          - A ALLOWS B and A PROHIBITS B
        """
        violations = []
        # Group relationships by node pairs
        pair_relations: Dict[Tuple[str, str], List[Tuple[str, Dict[str, Any]]]] = {}

        for u, v, data in self.graph.edges(data=True):
            pair = (u, v)
            rel = data.get("relation", "")
            if pair not in pair_relations:
                pair_relations[pair] = []
            pair_relations[pair].append((rel, data))

        # Contradictory relation sets
        conflict_sets = [
            ({"REQUIRES", "REQUIRED"}, {"PROHIBITS", "PROHIBITED", "FORBIDS", "EXCLUDES", "PREVENTS"}),
            ({"ALLOWS", "ALLOWED", "PERMITS", "PERMITTED"}, {"PROHIBITS", "PROHIBITED", "FORBIDS", "EXCLUDES", "PREVENTS"}),
            ({"COMPLIANT", "COMPLIES"}, {"VIOLATES", "NON_COMPLIANT"}),
        ]

        for (u, v), relations in pair_relations.items():
            # Check for direct conflicts on the same edge pair
            for i in range(len(relations)):
                for j in range(i + 1, len(relations)):
                    r1, d1 = relations[i]
                    r2, d2 = relations[j]
                    
                    is_conflict = False
                    for s1, s2 in conflict_sets:
                        if (r1 in s1 and r2 in s2) or (r1 in s2 and r2 in s1):
                            is_conflict = True
                            break
                            
                    if is_conflict:
                        violations.append({
                            "type": "Direct Conflict",
                            "source": u,
                            "target": v,
                            "relation1": r1,
                            "relation2": r2,
                            "metadata1": d1,
                            "metadata2": d2,
                            "description": f"Direct contradiction detected: '{u}' both {r1} and {r2} '{v}'."
                        })

        # Also search for indirect constraints via paths
        # E.g., if A REQUIRES B, and B REQUIRES C, but A PROHIBITS C.
        nodes = list(self.graph.nodes)
        for i, src in enumerate(nodes):
            for dest in nodes:
                if src == dest:
                    continue
                
                # Check if there is a 'PROHIBITS' or similar relation directly
                prohibits_rels = {"PROHIBITS", "PROHIBITED", "FORBIDS", "EXCLUDES", "PREVENTS"}
                direct_prohibits = []
                if self.graph.has_edge(src, dest):
                    for edge_key in self.graph[src][dest]:
                        edge_data = self.graph[src][dest][edge_key]
                        if edge_data.get("relation") in prohibits_rels:
                            direct_prohibits.append(edge_data)
                
                if direct_prohibits:
                    # Look for positive path (e.g. REQUIRES, ALLOWS) between src and dest
                    # Let's define positive edges
                    pos_rels = {"REQUIRES", "REQUIRED", "ALLOWS", "ALLOWED", "PERMITS", "PERMITTED", "HAS", "CONTAINS"}
                    
                    # Construct a temporary subgraph with only positive relationships
                    pos_edges = []
                    for u, v, data in self.graph.edges(data=True):
                        if data.get("relation") in pos_rels:
                            pos_edges.append((u, v))
                            
                    temp_pos_graph = nx.DiGraph(pos_edges)
                    if temp_pos_graph.has_node(src) and temp_pos_graph.has_node(dest):
                        try:
                            paths = list(nx.all_simple_paths(temp_pos_graph, src, dest, cutoff=4))
                            for path in paths:
                                if len(path) > 2:
                                    violations.append({
                                        "type": "Indirect Conflict",
                                        "source": src,
                                        "target": dest,
                                        "path": path,
                                        "direct_relation": direct_prohibits[0].get("relation"),
                                        "description": f"Indirect conflict: '{src}' directly prohibits '{dest}', but there is a positive constraint path: {' -> '.join(path)}."
                                    })
                        except nx.NetworkXNoPath:
                            pass

        return violations
