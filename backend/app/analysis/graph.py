import networkx as nx
from collections import defaultdict

def build_graph(nodes, edges):
    """edges: iterable of (source_path,target_path,rel_type) with target not None. Edge A->B means A depends on B."""
    g=nx.DiGraph()
    for n in nodes: g.add_node(n)
    for s,t,rel in edges:
        if t is None: continue
        if s not in g: g.add_node(s)
        if t not in g: g.add_node(t)
        g.add_edge(s,t,relationship_type=rel)
    return g

def direct_dependencies(g,node): return sorted(g.successors(node)) if node in g else []
def direct_dependents(g,node): return sorted(g.predecessors(node)) if node in g else []
def transitive(g,node,reverse=False):
    if node not in g: return []
    gg = g.reverse() if reverse else g
    seen=set(); frontier=list(gg.successors(node))
    # BFS layers recording depth
    depth={}
    from collections import deque
    q=deque()
    for f in frontier: q.append((f,1))
    visited={node}
    while q:
        n,d=q.popleft()
        if n in visited: continue
        visited.add(n); depth[n]=d
        for nb in gg.successors(n):
            if nb not in visited: q.append((nb,d+1))
    return [{"path":k,"depth":v} for k,v in sorted(depth.items(), key=lambda x:(x[1],x[0]))]

def depth_of(g,node):
    """Shortest dependency-chain length to a leaf (0 if none). BFS on reversed?? compute longest simple-ish via BFS shortest to leaf is ill-defined with cycles; use shortest path-to-leaf via networkx on DAG condensation."""
    if node not in g or g.out_degree(node)==0: return 0
    try:
        cond=nx.condensation(g)
        # map node->component
        comp={}
        for cid,members in cond.graph.get("mapping",{}).items() if hasattr(cond.graph.get("mapping",{}),"items") else []: pass
        # simpler: BFS depth = max BFS distance following successors (cycle-safe via visited per path shortest layers)
        seen={node:0}; frontier=[node]; d=0; maxd=0
        visited={node}
        while frontier:
            nxt=[]
            for n in frontier:
                for nb in g.successors(n):
                    if nb not in visited: visited.add(nb); nxt.append(nb)
            if nxt: d+=1; maxd=d
            frontier=nxt
        return maxd
    except Exception: return 0

def metrics(g):
    n=g.number_of_nodes(); e=g.number_of_edges()
    between={}
    if n>2 and e:
        try: between=nx.betweenness_centrality(g)
        except Exception: between={}
    comps=[]
    if n:
        comps=[sorted(c) for c in nx.weakly_connected_components(g)]
        comps.sort(key=lambda c:(-len(c),c[0] if c else ""))
    degrees={node:{"in_degree":g.in_degree(node),"out_degree":g.out_degree(node),"betweenness":round(float(between.get(node,0)),6)} for node in g.nodes()}
    hubs=sorted(degrees.items(), key=lambda x:(-x[1]["in_degree"],x[0]))[:10]
    fanout=sorted(degrees.items(), key=lambda x:(-x[1]["out_degree"],x[0]))[:10]
    return {"node_count":n,"edge_count":e,"component_count":len(comps),
            "components":[{"size":len(c),"files":c[:50]} for c in comps],
            "degrees":degrees,
            "most_depended_upon":[{"path":p,**v} for p,v in hubs],
            "highest_fan_out":[{"path":p,**v} for p,v in fanout],
            "has_cycles": not nx.is_directed_acyclic_graph(g) if n else False,
            "cycle_count_estimate": len(list(nx.simple_cycles(g))) if n and e and n<=200 else (0 if nx.is_directed_acyclic_graph(g) else -1)}

def impact(g,node):
    direct_dep = direct_dependents(g,node)          # files that depend on node (reverse)
    trans = transitive(g,node,reverse=True)          # transitive dependents with depth
    trans_paths=[t["path"] for t in trans]
    direct_set=set(direct_dep)
    # explainability: why included = shortest reverse path
    gg=g.reverse()
    explanations=[]
    for t in trans:
        p=t["path"]
        try: path=nx.shortest_path(gg,node,p)
        except Exception: path=[node,p]
        explanations.append({"path":p,"depth":t["depth"],"direct":p in direct_set,"reason":f"{path[0]} depends (transitively) via {' -> '.join(path)}"})
        # note path is node <- ... in reverse graph terms; present as chain
    # normalized score: weights 0.4/0.4/0.2
    max_in = max([g.in_degree(n) for n in g.nodes()], default=1) or 1
    bet={}
    if g.number_of_nodes()>2:
        try: bet=nx.betweenness_centrality(g)
        except Exception: bet={}
    max_bet=max(bet.values(),default=0) or 1
    total=len(trans_paths) or 1
    nd=len(direct_dep)/max_in; nt=len(trans_paths)/max(1,g.number_of_nodes())
    nc=float(bet.get(node,0))/max_bet if bet else 0
    score=round(0.4*nd+0.4*nt+0.2*nc,4)
    test_files=[p for p in trans_paths if is_test_path(p)]
    if is_test_path(node): test_files.append(node)
    return {"file":node,"direct_dependents":sorted(direct_dep),
            "transitive_dependents":trans_paths,"transitive_with_depth":trans,
            "affected_count":len(trans_paths),"explanations":explanations,
            "impact_score":score,
            "score_breakdown":{"direct_dependents_normalized":round(nd,4),"transitive_normalized":round(nt,4),"centrality_normalized":round(nc,4),"weights":{"direct":0.4,"transitive":0.4,"centrality":0.2}},
            "suggested_tests":sorted(set(test_files)),
            "note":"Heuristic score, not a defect probability."}

def is_test_path(p):
    low=p.lower(); parts=low.split("/")
    names={"test","tests","__tests__","spec"}
    base=parts[-1]
    return any(x in parts for x in names) or base.startswith("test_") or ".test." in base or ".spec." in base or base.endswith("_test.py") or base.endswith("test.py")
