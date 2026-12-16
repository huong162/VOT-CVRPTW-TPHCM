# -*- coding: utf-8 -*-
"""
vrp_vot.py - Sensitivity Analysis of the Value of Time (VOT) in Capacitated Vehicle
Routing with Time Windows (CVRPTW) on the directed road network of Ho Chi Minh City.
Code accompanying the JTST manuscript.

Method
  1. Directed drive network of central HCMC from OpenStreetMap (OSMnx), largest strongly
     connected component (one-way streets respected).
  2. Edge travel times from class-based speeds for two scenarios (off-peak / peak).
  3. For each VOT level, the generalized cost of an edge is  g_e = c_km*len_e + VOT*t_e .
     Customer-to-customer paths are re-computed with Dijkstra on g_e, so the PATH between
     two customers can change with VOT (path flexibility on the road network).
  4. CVRPTW solved with Google OR-Tools (guided local search) on the generalized cost matrix.
  5. Indicators: distance, travel time, cost, vehicles, path divergence, route change index,
     and the cost gap of ignoring VOT (distance-optimal and time-optimal baselines).

Usage
  Colab/real network : python vrp_vot.py --out outputs
  Quick test (no OSM) : python vrp_vot.py --synthetic --out test_outputs --sizes 20 --seeds 2
"""
import argparse, json, math, os, time, warnings
import numpy as np
import pandas as pd
import networkx as nx
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

warnings.filterwarnings("ignore")
try:
    from ortools.constraint_solver import pywrapcp, routing_enums_pb2
    HAS_ORTOOLS = True
except ImportError:
    HAS_ORTOOLS = False
try:
    import osmnx as ox
except ImportError:
    ox = None

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})

# ----------------------------------------------------------------------------- PARAMETERS
# All monetary values in VND. EDIT + CITE SOURCES in the paper (Bảng 1).
CFG = dict(
    center=(10.7769, 106.7009),   # Ben Thanh area, central HCMC
    radius_m=3500,                # study area radius
    # c_km: fuel 1.72 L/100 km (Honda Wave Alpha 110, manufacturer) x 19,100 VND/L (E10 RON95-III,
    #       19/11/2026) ~= 329 VND/km + ~100 VND/km maintenance (assumption) ~= 430 VND/km;
    #       the paper uses 400 VND/km (see Section 3.3)  [comment updated; value unchanged]
    c_km=400,
    # fixed cost = one driver shift: 10 mil VND/month / (26 days x 2 shifts) ~= 190,000 VND/shift
    fixed_cost=190000,
    vot_real_band=(43000, 67000), # realistic VOT band: shipper income 9-14 mil VND/month / 208 h
    vot_levels=[0, 10000, 20000, 30000, 45000, 60000, 80000, 100000, 150000, 200000],  # VND/h
    capacity=30,                  # vehicle capacity (units, e.g. parcels / kg)
    demand_range=(1, 5),
    n_vehicles=25,
    service_min=3,                # service time per customer (min)
    horizon=(8 * 60, 12 * 60),    # shift 08:00-12:00 (minutes)
    tw_width_min=60,              # customer time window width (min)
    time_limit_s=15,              # OR-Tools time limit per solve
    vot_ref_timeopt=100000,       # VOT used for the time-only baseline (c_km = 0)
    # free-flow / off-peak speeds by OSM highway class (km/h) [ASSUMPTION]
    speed_offpeak={"motorway": 60, "trunk": 40, "primary": 32, "secondary": 28, "tertiary": 25,
                   "unclassified": 20, "residential": 20, "living_street": 12, "service": 12},
    # peak-hour multipliers: arterials congest more than local streets [ASSUMPTION]
    peak_factor={"motorway": 0.55, "trunk": 0.40, "primary": 0.40, "secondary": 0.50, "tertiary": 0.60,
                 "unclassified": 0.75, "residential": 0.75, "living_street": 0.85, "service": 0.85},
    default_speed=20,
)
SEED0 = 2026


def log(m):
    print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)


# ----------------------------------------------------------------------------- NETWORK
def _hwy(h):
    if isinstance(h, list):
        h = h[0]
    h = str(h).replace("_link", "")
    return h


def build_network(args):
    if args.synthetic:
        return synthetic_network()
    if ox is None:
        raise ImportError("Cần cài osmnx: pip install osmnx")
    log(f"Tải mạng đường có hướng OSM quanh {CFG['center']} bán kính {CFG['radius_m']} m")
    G = ox.graph_from_point(CFG["center"], dist=CFG["radius_m"], network_type="drive", simplify=True)
    try:
        G = ox.truncate.largest_component(G, strongly=True)           # osmnx >= 2.0
    except AttributeError:
        G = ox.utils_graph.get_largest_component(G, strongly=True)    # osmnx 1.x
    for u, v, k, d in G.edges(keys=True, data=True):
        d["hwy"] = _hwy(d.get("highway", "unclassified"))
        d["oneway_flag"] = bool(d.get("oneway", False))
    return G


def synthetic_network(n=30, spacing=150, seed=1):
    """TEST ONLY: directed grid with random one-way streets and road classes."""
    rng = np.random.default_rng(seed)
    G = nx.MultiDiGraph()
    for i in range(n):
        for j in range(n):
            G.add_node(i * n + j, x=106.68 + j * 0.0014, y=10.76 + i * 0.0014)
    def cls(i, j, horiz):
        k = i if horiz else j
        return "primary" if k % 10 == 0 else ("secondary" if k % 5 == 0 else "residential")
    for i in range(n):
        for j in range(n):
            for di, dj, horiz in [(0, 1, True), (1, 0, False)]:
                a, b = i * n + j, (i + di) * n + (j + dj)
                if i + di >= n or j + dj >= n:
                    continue
                c = cls(i, j, horiz)
                L = spacing * rng.uniform(0.8, 1.3)
                ow = c == "residential" and rng.random() < 0.3
                G.add_edge(a, b, length=L, hwy=c, oneway_flag=ow)
                if not ow or rng.random() < 0.5:
                    G.add_edge(b, a, length=L, hwy=c, oneway_flag=ow)
    big = max(nx.strongly_connected_components(G), key=len)
    return G.subgraph(big).copy()


def set_speeds(G, scenario):
    G.graph["scenario"] = scenario
    for u, v, k, d in G.edges(keys=True, data=True):
        h = d["hwy"]
        s = CFG["speed_offpeak"].get(h, CFG["default_speed"])
        if scenario == "peak":
            s *= CFG["peak_factor"].get(h, 0.7)
        d["speed"] = s
        d["tt"] = d["length"] / 1000 / s * 3600   # seconds


def network_stats(G):
    lens = [d["length"] for _, _, d in G.edges(data=True)]
    ow = np.mean([d["oneway_flag"] for _, _, d in G.edges(data=True)])
    hw = pd.Series([d["hwy"] for _, _, d in G.edges(data=True)]).value_counts(normalize=True)
    st = {"n_nodes": G.number_of_nodes(), "n_edges": G.number_of_edges(),
          "total_km": float(sum(lens) / 1000), "mean_edge_m": float(np.mean(lens)),
          "oneway_share": float(ow), "class_share": hw.round(4).to_dict()}
    for sc in ["offpeak", "peak"]:
        set_speeds(G, sc)
        L = np.array([d["length"] for _, _, d in G.edges(data=True)])
        T = np.array([d["tt"] for _, _, d in G.edges(data=True)])
        st[f"mean_speed_{sc}_kmh"] = float(L.sum() / 1000 / (T.sum() / 3600))
    return st


# ----------------------------------------------------------------------------- PATHS
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra as sp_dijkstra


def _edge_arrays(G):
    key = "_arr"
    if key not in G.graph or G.graph.get("_arr_scn") != G.graph.get("scenario"):
        nodes = list(G.nodes); idx = {v: i for i, v in enumerate(nodes)}
        U, V, L, T = [], [], [], []
        for u, v, d in G.edges(data=True):
            U.append(idx[u]); V.append(idx[v]); L.append(max(d["length"], 0.01)); T.append(max(d["tt"], 0.001))
        G.graph[key] = (nodes, idx, np.array(U), np.array(V), np.array(L), np.array(T))
        G.graph["_arr_scn"] = G.graph.get("scenario")
    return G.graph[key]


def od_matrices(G, cust_nodes, c_km, vot):
    """Generalized-cost (g = c_km*km + VOT*h) shortest paths between all customer nodes on the
    directed road network. Returns cost (VND), dist (m), time (s) matrices and paths."""
    nodes, idx, U, V, L, T = _edge_arrays(G)
    g = c_km * L / 1000 + vot * T / 3600 + 1e-9
    o = np.lexsort((g, V, U))                         # keep cheapest parallel edge per (u,v)
    U2, V2, g2, L2, T2 = U[o], V[o], g[o], L[o], T[o]
    keep = np.r_[True, (U2[1:] != U2[:-1]) | (V2[1:] != V2[:-1])]
    U2, V2, g2, L2, T2 = U2[keep], V2[keep], g2[keep], L2[keep], T2[keep]
    N = len(nodes)
    A = csr_matrix((g2, (U2, V2)), shape=(N, N))
    eL = dict(zip(zip(U2.tolist(), V2.tolist()), zip(L2.tolist(), T2.tolist())))
    src = [idx[v] for v in cust_nodes]
    dist, pred = sp_dijkstra(A, directed=True, indices=src, return_predecessors=True)
    n = len(cust_nodes)
    C = np.zeros((n, n)); D = np.zeros((n, n)); Tm = np.zeros((n, n)); P = {}
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            t = src[j]; path = [t]
            while path[-1] != src[i]:
                pv = pred[i, path[-1]]
                if pv < 0:
                    raise RuntimeError("Không có đường đi – mạng không liên thông mạnh")
                path.append(pv)
            path.reverse()
            l = tt = 0.0
            for a, b in zip(path[:-1], path[1:]):
                e = eL[(a, b)]; l += e[0]; tt += e[1]
            C[i, j], D[i, j], Tm[i, j] = dist[i, src[j]], l, tt
            P[(i, j)] = tuple(nodes[k] for k in path)
    return C, D, Tm, P


# ----------------------------------------------------------------------------- INSTANCE
def make_instance(G, n_cust, seed):
    rng = np.random.default_rng(seed)
    nodes = list(G.nodes)
    xs = np.array([G.nodes[v]["x"] for v in nodes]); ys = np.array([G.nodes[v]["y"] for v in nodes])
    cx, cy = xs.mean(), ys.mean()
    depot = nodes[int(np.argmin((xs - cx) ** 2 + (ys - cy) ** 2))]   # central depot
    cust = list(rng.choice([v for v in nodes if v != depot], size=n_cust, replace=False))
    h0, h1 = CFG["horizon"]
    demand = [0] + list(rng.integers(CFG["demand_range"][0], CFG["demand_range"][1] + 1, n_cust))
    starts = rng.integers(h0, h1 - CFG["tw_width_min"] - CFG["service_min"] + 1, n_cust)
    tw = [(h0 * 60, h1 * 60)] + [(int(s * 60), int((s + CFG["tw_width_min"]) * 60)) for s in starts]
    return {"nodes": [depot] + cust, "demand": demand, "tw": tw, "seed": int(seed)}


# ----------------------------------------------------------------------------- SOLVERS
def solve_ortools(C, T, inst, init_routes=None):
    n = len(C); K = CFG["n_vehicles"]; svc = CFG["service_min"] * 60
    mgr = pywrapcp.RoutingIndexManager(n, K, 0)
    R = pywrapcp.RoutingModel(mgr)
    Ci = np.rint(C).astype(np.int64); Ti = np.rint(T).astype(np.int64)
    cost_cb = R.RegisterTransitCallback(lambda i, j: int(Ci[mgr.IndexToNode(i), mgr.IndexToNode(j)]))
    R.SetArcCostEvaluatorOfAllVehicles(cost_cb)
    time_cb = R.RegisterTransitCallback(
        lambda i, j: int(Ti[mgr.IndexToNode(i), mgr.IndexToNode(j)] + (svc if mgr.IndexToNode(i) != 0 else 0)))
    h1 = inst["tw"][0][1]
    R.AddDimension(time_cb, 3600 * 4, h1 + 3600 * 4, False, "Time")
    td = R.GetDimensionOrDie("Time")
    for node in range(1, n):
        td.CumulVar(mgr.NodeToIndex(node)).SetRange(*inst["tw"][node])
    for v in range(K):
        td.CumulVar(R.Start(v)).SetRange(*inst["tw"][0])
        td.CumulVar(R.End(v)).SetMin(inst["tw"][0][0])
    dem = inst["demand"]
    dem_cb = R.RegisterUnaryTransitCallback(lambda i: int(dem[mgr.IndexToNode(i)]))
    R.AddDimensionWithVehicleCapacity(dem_cb, 0, [CFG["capacity"]] * K, True, "Cap")
    R.SetFixedCostOfAllVehicles(int(CFG["fixed_cost"]))
    penalty = int(10 * Ci.max() + 10 * CFG["fixed_cost"])
    for node in range(1, n):
        R.AddDisjunction([mgr.NodeToIndex(node)], penalty)
    p = pywrapcp.DefaultRoutingSearchParameters()
    p.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    p.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    p.time_limit.FromSeconds(int(CFG["time_limit_s"]))
    sol = None
    if init_routes:
        # warm start: VOT levels are solved in increasing order and each level starts from the
        # previous plan. Higher VOT never lengthens any O-D travel time, so the previous plan
        # stays time-window feasible and the search can only improve on it.
        try:
            R.CloseModelWithParameters(p)
            rts = [[mgr.NodeToIndex(x) for x in r[1:-1]] for r in init_routes]
            rts += [[] for _ in range(K - len(rts))]
            init = R.ReadAssignmentFromRoutes(rts, True)
            if init is not None:
                sol = R.SolveFromAssignmentWithParameters(init, p)
        except Exception as e:
            log(f"  (khởi tạo ấm thất bại, giải lại từ đầu: {e})")
    if sol is None:
        sol = R.SolveWithParameters(p)
    if sol is None:
        return None
    routes = []
    for v in range(K):
        idx = R.Start(v); seq = []
        while not R.IsEnd(idx):
            seq.append(mgr.IndexToNode(idx)); idx = sol.Value(R.NextVar(idx))
        seq.append(0)
        if len(seq) > 2:
            routes.append(seq)
    return routes


def _route_feasible(seq, T, inst):
    t = inst["tw"][0][0]; svc = CFG["service_min"] * 60; load = 0
    for a, b in zip(seq[:-1], seq[1:]):
        t += T[a, b] + (svc if a != 0 else 0)
        if b != 0:
            t = max(t, inst["tw"][b][0])
            if t > inst["tw"][b][1]:
                return False
            load += inst["demand"][b]
    return load <= CFG["capacity"]


def solve_greedy(C, T, inst):
    """FALLBACK (test only, when OR-Tools is missing): cheapest feasible insertion."""
    n = len(C); routes = []
    order = sorted(range(1, n), key=lambda i: inst["tw"][i][0])
    for c in order:
        best = None
        for r_i, r in enumerate(routes):
            for pos in range(1, len(r)):
                cand = r[:pos] + [c] + r[pos:]
                if _route_feasible(cand, T, inst):
                    inc = C[r[pos - 1], c] + C[c, r[pos]] - C[r[pos - 1], r[pos]]
                    if best is None or inc < best[0]:
                        best = (inc, r_i, cand)
        if best is not None:
            routes[best[1]] = best[2]
        elif len(routes) < CFG["n_vehicles"] and _route_feasible([0, c, 0], T, inst):
            routes.append([0, c, 0])
    return routes


def solve(C, T, inst, init_routes=None):
    return solve_ortools(C, T, inst, init_routes) if HAS_ORTOOLS else solve_greedy(C, T, inst)


# ----------------------------------------------------------------------------- EVALUATION
def evaluate(routes, D, T, vot):
    dist = sum(D[a, b] for r in routes for a, b in zip(r[:-1], r[1:]))
    tt = sum(T[a, b] for r in routes for a, b in zip(r[:-1], r[1:]))
    served = sum(len(r) - 2 for r in routes)
    cost = CFG["c_km"] * dist / 1000 + vot * tt / 3600 + CFG["fixed_cost"] * len(routes)
    return {"dist_km": dist / 1000, "time_h": tt / 3600, "cost": cost, "veh": len(routes), "served": served}


def arc_set(routes):
    return {(a, b) for r in routes for a, b in zip(r[:-1], r[1:])}


def jaccard_dist(A, B):
    return 1 - len(A & B) / max(len(A | B), 1)


# ----------------------------------------------------------------------------- EXPERIMENT
def run(args):
    os.makedirs(args.out, exist_ok=True)
    fig_dir, tab_dir = os.path.join(args.out, "figures"), os.path.join(args.out, "tables")
    os.makedirs(fig_dir, exist_ok=True); os.makedirs(tab_dir, exist_ok=True)
    log(f"Bộ giải: {'OR-Tools (Guided Local Search)' if HAS_ORTOOLS else 'CHÈN THAM LAM (chỉ để kiểm thử)'}")
    G = build_network(args)
    NS = network_stats(G)
    log(f"Mạng: {NS['n_nodes']:,} nút, {NS['n_edges']:,} cung, {NS['total_km']:.0f} km, "
        f"{NS['oneway_share']:.1%} cung một chiều; tốc độ TB ngoài/trong cao điểm "
        f"{NS['mean_speed_offpeak_kmh']:.1f}/{NS['mean_speed_peak_kmh']:.1f} km/h")

    rows, pdiv, example = [], [], None
    vots = sorted(CFG["vot_levels"]); c_km = CFG["c_km"]
    for sc in args.scenarios:
        set_speeds(G, sc)
        for n_c in args.sizes:
            for s in range(args.seeds):
                inst = make_instance(G, n_c, SEED0 + 1000 * n_c + s)
                t0 = time.time()
                # O-D matrices for every VOT level (paths re-chosen on the directed network)
                M = {vot: od_matrices(G, inst["nodes"], c_km, float(vot)) for vot in vots}
                C0, D0, T0, P0 = M[0]
                Ct, Dt, Tt, Pt = od_matrices(G, inst["nodes"], 0.0, CFG["vot_ref_timeopt"])   # pure time
                R_cold = solve(C0, T0, inst)
                R_time = solve(Ct, Tt, inst)
                # forward pass: VOT ascending, each level warm-started from the previous plan
                fwd = {vots[0]: R_cold}; prev = R_cold
                for vot in vots[1:]:
                    fwd[vot] = solve(M[vot][0], M[vot][2], inst, init_routes=prev); prev = fwd[vot]
                # backward pass: VOT descending, warm-started from the next higher level, so every
                # level (including VOT = 0) receives a comparable search effort
                bwd = {vots[-1]: fwd[vots[-1]]}; prev = fwd[vots[-1]]
                for vot in reversed(vots[:-1]):
                    bwd[vot] = solve(M[vot][0], M[vot][2], inst, init_routes=prev); prev = bwd[vot]
                plan, src_bwd = {}, {}
                for vot in vots:
                    D, T = M[vot][1], M[vot][2]
                    cf, cb = evaluate(fwd[vot], D, T, vot)["cost"], evaluate(bwd[vot], D, T, vot)["cost"]
                    plan[vot] = bwd[vot] if cb < cf - 1e-6 else fwd[vot]
                    src_bwd[vot] = int(cb < cf - 1e-6)
                R_dist = plan[0]                                   # best distance-optimal plan found
                A0 = arc_set(R_dist)
                for vot in vots:
                    C, D, T, P = M[vot]
                    Rv = plan[vot]
                    ev = evaluate(Rv, D, T, vot)
                    evr = evaluate(R_dist, D, T, vot)      # same visiting order, paths re-chosen for this VOT
                    evd = evaluate(R_dist, D0, T0, vot)    # distance-optimal plan, valued at this VOT
                    evt = evaluate(R_time, Dt, Tt, vot)    # time-optimal plan, valued at this VOT
                    diff = [k for k in P if P[k] != P0[k]]
                    det = [D[k] / D0[k] - 1 for k in diff if D0[k] > 0]
                    sav = [1 - T[k] / T0[k] for k in diff if T0[k] > 0]
                    pdiv.append({"scenario": sc, "n": n_c, "seed": s, "vot": vot,
                                 "share_paths_changed": len(diff) / len(P),
                                 "mean_extra_dist": float(np.mean(det)) if det else 0.0,
                                 "mean_time_saving": float(np.mean(sav)) if sav else 0.0})
                    best = min(ev["cost"], evd["cost"], evt["cost"], evr["cost"])
                    rows.append({"scenario": sc, "n": n_c, "seed": s, "vot": vot, **ev,
                                 "rci": jaccard_dist(arc_set(Rv), A0),
                                 "best_cost": best, "vot_plan_is_best": int(ev["cost"] <= best + 1e-6),
                                 "from_backward": src_bwd[vot],
                                 "gap_distopt": (evd["cost"] - best) / evd["cost"],
                                 "gap_timeopt": (evt["cost"] - best) / evt["cost"],
                                 "gap_repath": (evd["cost"] - evr["cost"]) / evd["cost"],
                                 "served_distopt": evd["served"], "served_timeopt": evt["served"]})
                    if example is None and vot == vots[-1] and sc == args.scenarios[-1]:
                        example = {"inst": inst, "R0": R_dist, "Rv": Rv, "P0": P0, "Pv": P, "vot": vot, "sc": sc}
                log(f"  {sc:7s} n={n_c:3d} seed={s} xong ({time.time() - t0:.0f}s)")

    df = pd.DataFrame(rows); dp = pd.DataFrame(pdiv)
    df.to_csv(os.path.join(tab_dir, "ket_qua_chi_tiet.csv"), index=False, encoding="utf-8-sig")
    dp.to_csv(os.path.join(tab_dir, "do_lech_duong_di.csv"), index=False, encoding="utf-8-sig")
    tables(df, dp, NS, tab_dir)
    figures(G, df, dp, example, fig_dir)
    R = summarize(df, dp, NS)
    R["solver"] = "OR-Tools GLS" if HAS_ORTOOLS else "greedy-insertion (TEST ONLY)"
    R["config"] = {k: v for k, v in CFG.items()}
    R["design"] = {"scenarios": args.scenarios, "sizes": args.sizes, "seeds": args.seeds,
                   "time_limit_s": CFG["time_limit_s"]}
    with open(os.path.join(args.out, "results.json"), "w", encoding="utf-8") as f:
        json.dump(R, f, ensure_ascii=False, indent=2, default=str)
    write_summary(R, args.out)
    log(f"XONG → {args.out}")


# ----------------------------------------------------------------------------- OUTPUTS
SC_VI = {"offpeak": "Ngoài cao điểm", "peak": "Cao điểm"}


def tables(df, dp, NS, tab_dir):
    t2 = pd.DataFrame([
        ["Số nút / số cung có hướng", f"{NS['n_nodes']:,} / {NS['n_edges']:,}"],
        ["Tổng chiều dài mạng (km)", f"{NS['total_km']:.1f}"],
        ["Chiều dài cung trung bình (m)", f"{NS['mean_edge_m']:.1f}"],
        ["Tỷ lệ cung một chiều", f"{NS['oneway_share']:.1%}"],
        ["Tốc độ TB toàn mạng – ngoài cao điểm (km/h)", f"{NS['mean_speed_offpeak_kmh']:.1f}"],
        ["Tốc độ TB toàn mạng – cao điểm (km/h)", f"{NS['mean_speed_peak_kmh']:.1f}"],
    ], columns=["Đặc trưng", "Giá trị"])
    t2.to_csv(os.path.join(tab_dir, "Bang2_Dac_trung_mang_duong.csv"), index=False, encoding="utf-8-sig")

    g = df.groupby(["scenario", "n", "vot"])
    t3 = g.agg(dist_km=("dist_km", "mean"), dist_sd=("dist_km", "std"), time_h=("time_h", "mean"),
               time_sd=("time_h", "std"), cost=("cost", "mean"), veh=("veh", "mean"),
               rci=("rci", "mean")).reset_index()
    p = dp.groupby(["scenario", "n", "vot"])["share_paths_changed"].mean().reset_index()
    t3 = t3.merge(p, on=["scenario", "n", "vot"])
    t3.round(4).to_csv(os.path.join(tab_dir, "Bang3_Ket_qua_theo_VOT.csv"), index=False, encoding="utf-8-sig")

    t4 = g.agg(gap_distopt=("gap_distopt", "mean"), gap_distopt_sd=("gap_distopt", "std"),
               gap_repath=("gap_repath", "mean"), gap_repath_sd=("gap_repath", "std"),
               gap_timeopt=("gap_timeopt", "mean"), gap_timeopt_sd=("gap_timeopt", "std")).reset_index()
    (t4.assign(**{c: 100 * t4[c] for c in t4.columns if c.startswith("gap")}).round(3)
       .to_csv(os.path.join(tab_dir, "Bang4_Ton_that_khi_bo_qua_VOT_pct.csv"), index=False, encoding="utf-8-sig"))


def _vot_band(ax):
    a, b = CFG["vot_real_band"]
    ax.axvspan(a / 1000, b / 1000, color="#f1c40f", alpha=0.18, lw=0)


def _band(ax, x, m, s, label, **kw):
    ax.plot(x, m, marker="o", ms=3, label=label, **kw)
    ax.fill_between(x, m - s, m + s, alpha=0.15)


def _fig_network(G, ex, fig_dir):
    fig, ax = plt.subplots(figsize=(6.5, 6.5))
    for u, v, d in G.edges(data=True):
        a, b = G.nodes[u], G.nodes[v]
        ax.plot([a["x"], b["x"]], [a["y"], b["y"]], color="#e74c3c" if d["oneway_flag"] else "#bbbbbb", lw=0.3)
    if ex:
        pts = ex["inst"]["nodes"]
        ax.scatter([G.nodes[v]["x"] for v in pts[1:]], [G.nodes[v]["y"] for v in pts[1:]], s=14, c="#2c7fb8", zorder=3, label="Khách hàng")
        ax.scatter(G.nodes[pts[0]]["x"], G.nodes[pts[0]]["y"], s=120, marker="*", c="black", zorder=4, label="Kho")
        ax.legend(loc="lower right")
    ax.set_xlabel("Kinh độ"); ax.set_ylabel("Vĩ độ"); ax.set_aspect("equal")
    ax.set_title("Mạng đường có hướng (đỏ: đường một chiều) và một bài toán mẫu", fontsize=9)
    plt.tight_layout(); plt.savefig(os.path.join(fig_dir, "Hinh2_Mang_duong_va_bai_toan_mau.png"), dpi=300); plt.close("all")


def figures(G, df, dp, ex, fig_dir):
    # Fig 2: network + example instance
    if G is not None:
        _fig_network(G, ex, fig_dir)
    # Fig 3: path divergence vs VOT
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
    for sc, gdf in dp.groupby("scenario"):
        a = gdf.groupby("vot").agg(m=("share_paths_changed", "mean"), s=("share_paths_changed", "std")).fillna(0)
        _band(axes[0], a.index / 1000, 100 * a["m"], 100 * a["s"], SC_VI.get(sc, sc))
        b = gdf.groupby("vot").agg(d=("mean_extra_dist", "mean"), t=("mean_time_saving", "mean"))
        axes[1].plot(b.index / 1000, 100 * b["d"], marker="o", ms=3, label=f"Tăng quãng đường – {SC_VI.get(sc, sc)}")
        axes[1].plot(b.index / 1000, 100 * b["t"], marker="s", ms=3, ls="--", label=f"Giảm thời gian – {SC_VI.get(sc, sc)}")
    axes[0].set_xlabel("VOT (nghìn đồng/giờ)"); axes[0].set_ylabel("% cặp O–D đổi đường đi"); axes[0].legend()
    for ax in axes: _vot_band(ax)
    axes[1].set_xlabel("VOT (nghìn đồng/giờ)"); axes[1].set_ylabel("% so với đường ngắn nhất"); axes[1].legend(fontsize=7)
    plt.tight_layout(); plt.savefig(os.path.join(fig_dir, "Hinh3_Do_lech_duong_di.png"), dpi=300); plt.close("all")

    # Fig 4: distance & time vs VOT
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
    for (sc, n), gdf in df.groupby(["scenario", "n"]):
        a = gdf.groupby("vot").agg(d=("dist_km", "mean"), ds=("dist_km", "std"), t=("time_h", "mean"), ts=("time_h", "std")).fillna(0)
        lab = f"{SC_VI.get(sc, sc)}, n={n}"
        _band(axes[0], a.index / 1000, a["d"], a["ds"], lab); _band(axes[1], a.index / 1000, a["t"], a["ts"], lab)
    axes[0].set_ylabel("Tổng quãng đường (km)"); axes[1].set_ylabel("Tổng thời gian di chuyển (giờ)")
    for ax in axes: ax.set_xlabel("VOT (nghìn đồng/giờ)"); _vot_band(ax)
    axes[0].legend(fontsize=7)
    plt.tight_layout(); plt.savefig(os.path.join(fig_dir, "Hinh4_Quang_duong_thoi_gian_theo_VOT.png"), dpi=300); plt.close("all")

    # Fig 5: cost gap of ignoring VOT
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), sharey=False)
    for (sc, n), gdf in df.groupby(["scenario", "n"]):
        a = gdf.groupby("vot").agg(g1=("gap_distopt", "mean"), s1=("gap_distopt", "std"), g2=("gap_timeopt", "mean"), s2=("gap_timeopt", "std"), g3=("gap_repath", "mean")).fillna(0)
        lab = f"{SC_VI.get(sc, sc)}, n={n}"
        l, = axes[0].plot(a.index / 1000, 100 * a["g1"], marker="o", ms=3, label=lab)
        axes[0].plot(a.index / 1000, 100 * a["g3"], ls="--", color=l.get_color(), lw=1)
        _band(axes[1], a.index / 1000, 100 * a["g2"], 100 * a["s2"], lab)
    axes[0].set_title("Phương án tối ưu quãng đường (nét đứt: chỉ do chọn lại đường đi)", fontsize=9); axes[1].set_title("Phương án tối ưu thời gian", fontsize=9)
    for ax in axes:
        ax.axhline(0, color="grey", lw=0.8); ax.set_xlabel("VOT (nghìn đồng/giờ)"); ax.set_ylabel("Chi phí vượt so với tối ưu theo VOT (%)"); _vot_band(ax)
    axes[0].legend(fontsize=7)
    plt.tight_layout(); plt.savefig(os.path.join(fig_dir, "Hinh7_Ton_that_khi_bo_qua_VOT.png"), dpi=300); plt.close("all")

    # Fig 6: route change index & vehicles
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
    for (sc, n), gdf in df.groupby(["scenario", "n"]):
        a = gdf.groupby("vot").agg(r=("rci", "mean"), rs=("rci", "std"), v=("veh", "mean"), vs=("veh", "std")).fillna(0)
        lab = f"{SC_VI.get(sc, sc)}, n={n}"
        _band(axes[0], a.index / 1000, a["r"], a["rs"], lab); _band(axes[1], a.index / 1000, a["v"], a["vs"], lab)
    axes[0].set_ylabel("Chỉ số thay đổi lộ trình (Jaccard)"); axes[1].set_ylabel("Số xe sử dụng")
    for ax in axes: ax.set_xlabel("VOT (nghìn đồng/giờ)"); _vot_band(ax)
    axes[0].legend(fontsize=7)
    plt.tight_layout(); plt.savefig(os.path.join(fig_dir, "Hinh5_Thay_doi_lo_trinh_va_so_xe.png"), dpi=300); plt.close("all")

    # Fig 7: example routes VOT=0 vs highest VOT
    if ex and G is not None:
        fig, axes = plt.subplots(1, 2, figsize=(11, 5.5))
        for ax, R, P, title in [(axes[0], ex["R0"], ex["P0"], "VOT = 0 (tối ưu quãng đường)"),
                                (axes[1], ex["Rv"], ex["Pv"], f"VOT = {ex['vot']/1000:.0f} nghìn đồng/giờ")]:
            for u, v in G.edges():
                a, b = G.nodes[u], G.nodes[v]; ax.plot([a["x"], b["x"]], [a["y"], b["y"]], color="#e5e5e5", lw=0.3)
            cmap = plt.get_cmap("tab20")
            for k, r in enumerate(R):
                for i, j in zip(r[:-1], r[1:]):
                    p = P[(i, j)]
                    ax.plot([G.nodes[q]["x"] for q in p], [G.nodes[q]["y"] for q in p], color=cmap(k % 20), lw=1.1)
            pts = ex["inst"]["nodes"]
            ax.scatter([G.nodes[v]["x"] for v in pts[1:]], [G.nodes[v]["y"] for v in pts[1:]], s=8, c="black", zorder=3)
            ax.scatter(G.nodes[pts[0]]["x"], G.nodes[pts[0]]["y"], s=100, marker="*", c="red", zorder=4)
            ax.set_title(title, fontsize=9); ax.set_aspect("equal"); ax.set_xticks([]); ax.set_yticks([])
        plt.tight_layout(); plt.savefig(os.path.join(fig_dir, "Hinh6_Lo_trinh_mau.png"), dpi=300); plt.close("all")


def summarize(df, dp, NS):
    vmax = max(CFG["vot_levels"]); R = {"network": NS}
    base = df[df.vot == 0].groupby(["scenario", "n"])[["dist_km", "time_h"]].mean()
    top = df[df.vot == vmax].groupby(["scenario", "n"])[["dist_km", "time_h"]].mean()
    ch = ((top - base) / base * 100).round(2)
    R["pct_change_0_to_max"] = {f"{a}_n{b}": v for (a, b), v in ch.to_dict(orient="index").items()}
    R["paths_changed_at_max"] = dp[dp.vot == vmax].groupby("scenario")["share_paths_changed"].mean().round(4).to_dict()
    R["rci_at_max"] = df[df.vot == vmax].groupby("scenario")["rci"].mean().round(4).to_dict()
    gd = df[df.vot > 0].groupby("vot")["gap_distopt"].mean()
    R["gap_distopt_by_vot_pct"] = (100 * gd).round(3).to_dict()
    gt = df[df.vot > 0].groupby("vot")["gap_timeopt"].mean()
    R["gap_timeopt_by_vot_pct"] = (100 * gt).round(3).to_dict()
    R["gap_distopt_max_pct"] = float(100 * gd.max()) if len(gd) else float("nan")
    R["gap_distopt_by_scenario_at_max_pct"] = (100 * df[df.vot == vmax].groupby("scenario")["gap_distopt"].mean()).round(3).to_dict()
    # elasticity of distance/time wrt VOT (arc elasticity, mean over adjacent positive levels)
    el = []
    for (sc, n), g in df.groupby(["scenario", "n"]):
        a = g.groupby("vot")[["dist_km", "time_h"]].mean()
        v = a.index.values
        for i in range(1, len(v) - 1):
            v1, v2 = v[i], v[i + 1]
            dv = (v2 - v1) / ((v2 + v1) / 2)
            el.append({"scenario": sc, "n": n,
                       "e_dist": ((a.dist_km.iloc[i + 1] - a.dist_km.iloc[i]) / ((a.dist_km.iloc[i + 1] + a.dist_km.iloc[i]) / 2)) / dv,
                       "e_time": ((a.time_h.iloc[i + 1] - a.time_h.iloc[i]) / ((a.time_h.iloc[i + 1] + a.time_h.iloc[i]) / 2)) / dv})
    e = pd.DataFrame(el)
    R["elasticity"] = e.groupby("scenario")[["e_dist", "e_time"]].mean().round(4).to_dict(orient="index") if len(e) else {}
    R["unserved_any"] = int((df["served"] < df["n"]).sum())
    R["vot_plan_best_share"] = float(df[df.vot > 0]["vot_plan_is_best"].mean())
    R["gap_repath_by_vot_pct"] = (100 * df[df.vot > 0].groupby("vot")["gap_repath"].mean()).round(3).to_dict()
    R["gap_repath_by_scenario_at_max_pct"] = (100 * df[df.vot == vmax].groupby("scenario")["gap_repath"].mean()).round(3).to_dict()
    R["backward_better_share"] = float(df[df.vot < vmax]["from_backward"].mean())
    lo, hi = CFG["vot_real_band"]
    real = [v for v in sorted(df.vot.unique()) if lo <= v <= hi] or [min(df.vot.unique(), key=lambda v: abs(v - (lo + hi) / 2))]
    R["real_band_levels"] = [int(v) for v in real]
    sub = df[df.vot.isin(real)]; subp = dp[dp.vot.isin(real)]
    R["real_band"] = {
        "paths_changed_pct": (100 * subp.groupby("scenario")["share_paths_changed"].mean()).round(2).to_dict(),
        "gap_distopt_pct": (100 * sub.groupby("scenario")["gap_distopt"].mean()).round(3).to_dict(),
        "gap_repath_pct": (100 * sub.groupby("scenario")["gap_repath"].mean()).round(3).to_dict(),
        "gap_timeopt_pct": (100 * sub.groupby("scenario")["gap_timeopt"].mean()).round(3).to_dict()}
    # distance / time change relative to the (bidirectionally improved) VOT = 0 plan, by scenario & size
    b0 = df[df.vot == 0].set_index(["scenario", "n", "seed"])[["dist_km", "time_h"]]
    bm = df[df.vot == vmax].set_index(["scenario", "n", "seed"])[["dist_km", "time_h"]]
    R["dist_time_change_pct_paired"] = (100 * (bm - b0) / b0).groupby(level=["scenario", "n"]).mean().round(2).to_dict(orient="index")
    R["dist_time_change_pct_paired"] = {f"{a}_n{b}": v for (a, b), v in R["dist_time_change_pct_paired"].items()}
    return R


def write_summary(R, out):
    N = R["network"]; vmax = max(CFG["vot_levels"])
    L = ["# Bảng giá trị để điền vào bản thảo (tự động sinh)", "",
         f"Bộ giải: {R['solver']}", "", "| Mã | Nội dung | Giá trị |", "|---|---|---|",
         f"| V1 | Số nút / số cung có hướng | {N['n_nodes']:,} / {N['n_edges']:,} |",
         f"| V2 | Tổng chiều dài mạng; tỷ lệ cung một chiều | {N['total_km']:.1f} km; {N['oneway_share']:.1%} |",
         f"| V3 | Tốc độ TB mạng ngoài / trong cao điểm | {N['mean_speed_offpeak_kmh']:.1f} / {N['mean_speed_peak_kmh']:.1f} km/h |",
         f"| V4 | % cặp O–D đổi đường khi VOT = {vmax/1000:.0f}k (theo kịch bản) | {R['paths_changed_at_max']} |",
         f"| V5 | % thay đổi quãng đường, thời gian từ VOT 0 → {vmax/1000:.0f}k | {R['pct_change_0_to_max']} |",
         f"| V6 | Chỉ số thay đổi lộ trình tại VOT max | {R['rci_at_max']} |",
         f"| V7 | Chi phí vượt (%) của phương án tối ưu quãng đường, theo VOT | {R['gap_distopt_by_vot_pct']} |",
         f"| V8 | Chi phí vượt lớn nhất của phương án tối ưu quãng đường | {R['gap_distopt_max_pct']:.2f}% |",
         f"| V9 | Chi phí vượt của phương án tối ưu quãng đường tại VOT max, theo kịch bản | {R['gap_distopt_by_scenario_at_max_pct']} |",
         f"| V10 | Chi phí vượt (%) của phương án tối ưu thời gian, theo VOT | {R['gap_timeopt_by_vot_pct']} |",
         f"| V11 | Độ co giãn TB của quãng đường / thời gian theo VOT | {R['elasticity']} |",
         f"| V12 | Số lần chạy có khách không được phục vụ | {R['unserved_any']} |",
         f"| V13 | Tỷ lệ lần chạy mà lời giải theo VOT tốt nhất (kiểm tra chất lượng bộ giải) | {R['vot_plan_best_share']:.1%} |",
         f"| V14 | Phần tiết kiệm chỉ do chọn lại đường đi (giữ nguyên thứ tự giao), theo VOT | {R['gap_repath_by_vot_pct']} |",
         f"| V15 | Phần tiết kiệm chỉ do chọn lại đường đi tại VOT max, theo kịch bản | {R['gap_repath_by_scenario_at_max_pct']} |",
         f"| V16 | Tỷ lệ mức VOT mà lượt ngược cho lời giải tốt hơn lượt xuôi | {R['backward_better_share']:.1%} |",
         f"| V17 | Vùng VOT thực tế {R['real_band_levels']}: % cặp O–D đổi đường | {R['real_band']['paths_changed_pct']} |",
         f"| V18 | Vùng VOT thực tế: chi phí vượt (%) của phương án tối ưu quãng đường | {R['real_band']['gap_distopt_pct']} |",
         f"| V19 | Vùng VOT thực tế: tiết kiệm (%) chỉ do chọn lại đường đi | {R['real_band']['gap_repath_pct']} |",
         f"| V20 | Vùng VOT thực tế: chi phí vượt (%) của phương án tối ưu thời gian | {R['real_band']['gap_timeopt_pct']} |",
         f"| V21 | % thay đổi quãng đường / thời gian từ VOT 0 → max (so sánh theo cặp) | {R['dist_time_change_pct_paired']} |"]
    with open(os.path.join(out, "results_summary.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L))
    print("\n".join(L))


def merge(dirs, out):
    """Combine per-scenario runs (e.g. outputs_offpeak + outputs_peak) into one result set."""
    import shutil
    os.makedirs(os.path.join(out, "figures"), exist_ok=True); os.makedirs(os.path.join(out, "tables"), exist_ok=True)
    df = pd.concat([pd.read_csv(os.path.join(d, "tables", "ket_qua_chi_tiet.csv")) for d in dirs], ignore_index=True)
    dp = pd.concat([pd.read_csv(os.path.join(d, "tables", "do_lech_duong_di.csv")) for d in dirs], ignore_index=True)
    js = [json.load(open(os.path.join(d, "results.json"), encoding="utf-8")) for d in dirs]
    NS = js[0]["network"]
    CFG.update({k: v for k, v in js[0]["config"].items() if k in CFG})
    df.to_csv(os.path.join(out, "tables", "ket_qua_chi_tiet.csv"), index=False, encoding="utf-8-sig")
    dp.to_csv(os.path.join(out, "tables", "do_lech_duong_di.csv"), index=False, encoding="utf-8-sig")
    tables(df, dp, NS, os.path.join(out, "tables"))
    figures(None, df, dp, None, os.path.join(out, "figures"))
    for d in dirs[::-1]:                       # network/route maps come from the individual runs
        for f in ["Hinh2_Mang_duong_va_bai_toan_mau.png", "Hinh6_Lo_trinh_mau.png"]:
            src = os.path.join(d, "figures", f)
            if os.path.exists(src) and not os.path.exists(os.path.join(out, "figures", f)):
                shutil.copy(src, os.path.join(out, "figures", f))
    R = summarize(df, dp, NS)
    R["solver"] = js[0].get("solver"); R["config"] = js[0]["config"]
    R["design"] = {"merged_from": dirs, "designs": [j.get("design") for j in js]}
    with open(os.path.join(out, "results.json"), "w", encoding="utf-8") as f:
        json.dump(R, f, ensure_ascii=False, indent=2, default=str)
    write_summary(R, out)
    log(f"ĐÃ GỘP {len(dirs)} lần chạy → {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="outputs")
    ap.add_argument("--synthetic", action="store_true", help="mạng lưới giả lập để KIỂM THỬ code")
    ap.add_argument("--scenarios", nargs="+", default=["offpeak", "peak"])
    ap.add_argument("--sizes", nargs="+", type=int, default=[50, 100])
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--time_limit", type=int, default=None)
    ap.add_argument("--merge", nargs="+", default=None, help="gộp các thư mục kết quả đã chạy")
    a = ap.parse_args()
    if a.merge:
        merge(a.merge, a.out)
        raise SystemExit
    if a.time_limit:
        CFG["time_limit_s"] = a.time_limit
    run(a)
