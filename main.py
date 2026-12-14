"""Exact minimum vertex cover via bitmask maximum independent set search.

For each graph the answer is N - alpha(G), where alpha is the size of a
maximum independent set.  The search works on Python integers as vertex
bitmasks (40 vertices fit comfortably), takes every vertex of degree at
most one into the independent set (always safe), splits each connected
component, and solves the remaining core as a maximum clique of the
complement graph with a greedy-colouring bound.  A greedy independent
set, improved by one-swaps, seeds the incumbent so weak branches prune
early.
"""

import os


def greedy_mis(adj, cand):
    """Size of a strong greedy independent set, used as the incumbent.

    First repeatedly take a vertex of smallest degree inside the
    remaining candidate mask.  Then improve by one-swaps: a vertex
    outside the set with exactly one neighbour inside can replace that
    neighbour, after which the set is refilled greedily; keep the swap
    only when the refilled set is larger.  A near-optimal incumbent
    prunes the exact clique search hard from the first node.
    """
    chosen = 0
    rest = cand
    while rest:
        pick = -1
        pick_deg = 100
        m = rest
        while m:
            lsb = m & -m
            v = lsb.bit_length() - 1
            deg = (adj[v] & rest).bit_count()
            if deg < pick_deg:
                pick_deg = deg
                pick = v
                if deg == 0:
                    break
            m ^= lsb
        chosen |= 1 << pick
        rest &= ~(adj[pick] | (1 << pick))
    for _ in range(10):
        improved = False
        outside = cand & ~chosen
        while outside and not improved:
            lsb = outside & -outside
            outside ^= lsb
            v = lsb.bit_length() - 1
            neighbours = adj[v] & chosen
            if neighbours.bit_count() != 1:
                continue
            trial = (chosen & ~neighbours) | lsb
            blocked = trial
            m = trial
            while m:
                bit = m & -m
                blocked |= adj[bit.bit_length() - 1]
                m ^= bit
            rest = cand & ~blocked
            while rest:
                pick = -1
                pick_deg = 100
                m = rest
                while m:
                    bit = m & -m
                    u = bit.bit_length() - 1
                    deg = (adj[u] & rest).bit_count()
                    if deg < pick_deg:
                        pick_deg = deg
                        pick = u
                    m ^= bit
                trial |= 1 << pick
                rest &= ~(adj[pick] | (1 << pick))
            if trial.bit_count() > chosen.bit_count():
                chosen = trial
                improved = True
        if not improved:
            break
    return chosen.bit_count()


def peel_leaves(adj, cand):
    """Take every vertex of degree at most one into the independent set.

    A leaf (or isolated vertex) belongs to some maximum independent set,
    so taking it and deleting its closed neighbourhood is always safe.
    Returns ``(taken, remaining_mask)``; the remainder is the 2-core,
    whose minimum degree is at least two.  Leaves are applied one at a
    time with a recheck, because taking a leaf also removes its
    neighbour and can turn other vertices into leaves.
    """
    taken = 0
    rest = cand
    while rest:
        low = 0
        m = rest
        while m:
            lsb = m & -m
            v = lsb.bit_length() - 1
            if (adj[v] & rest).bit_count() <= 1:
                low |= lsb
            m ^= lsb
        if not low:
            break
        progressed = False
        while low:
            lsb = low & -low
            low ^= lsb
            if rest & lsb:
                v = lsb.bit_length() - 1
                if (adj[v] & rest).bit_count() <= 1:
                    taken += 1
                    rest &= ~(adj[v] | lsb)
                    progressed = True
        if not progressed:
            break
    return taken, rest


def clique_mis(adj, cand, best):
    """Maximum independent set as a maximum clique of the complement.

    Tomita-style branch and bound: candidates are greedily coloured in
    the complement graph (each colour class is a clique of the original
    graph, meeting an independent set at most once), vertices are tried
    in decreasing colour order, and a branch is cut as soon as its
    colour bound cannot beat the incumbent -- strictly, so a branch
    that could win by exactly one is never pruned.  This is the faster
    engine on regular, medium and dense cores.
    """
    cadj = [cand & ~adj[v] & ~(1 << v) for v in range(len(adj))]

    def expand(size, rest):
        nonlocal best
        verts = []
        colors = []
        uncolored = rest
        color = 0
        while uncolored:
            color += 1
            avail = uncolored
            while avail:
                lsb = avail & -avail
                v = lsb.bit_length() - 1
                verts.append(v)
                colors.append(color)
                uncolored &= ~lsb
                avail &= ~(cadj[v] | lsb)
        for i in range(len(verts) - 1, -1, -1):
            if size + colors[i] <= best:
                return
            v = verts[i]
            bit = 1 << v
            nxt = rest & cadj[v]
            if nxt:
                expand(size + 1, nxt)
            elif size + 1 > best:
                best = size + 1
            rest &= ~bit

    expand(0, cand)
    return best


def solve_component(adj, cand):
    """Exact maximum independent set size for one connected component."""
    taken, core = peel_leaves(adj, cand)
    # Peeling can disconnect the core; solve each piece on its own.
    while core:
        seed = core & -core
        comp = seed
        frontier = seed
        while frontier:
            nxt = 0
            m = frontier
            while m:
                lsb = m & -m
                nxt |= adj[lsb.bit_length() - 1]
                m ^= lsb
            frontier = nxt & core & ~comp
            comp |= frontier
        core &= ~comp
        pop = comp.bit_count()
        if pop == 1:
            taken += 1
            continue
        incumbent = greedy_mis(adj, comp)
        # The colour-bound clique search on the peeled core proved
        # faster than degree branching on every core shape timed
        # (regular, dense, sparse, bipartite, crown, planted).
        taken += clique_mis(adj, comp, incumbent)
    return taken


def cover_size(n, adj):
    """Minimum vertex cover size = n - maximum independent set size."""
    remaining = (1 << n) - 1
    independent = 0
    while remaining:
        # Peel off one connected component with a bitmask flood fill.
        seed = remaining & -remaining
        comp = seed
        frontier = seed
        while frontier:
            nxt = 0
            m = frontier
            while m:
                lsb = m & -m
                nxt |= adj[lsb.bit_length() - 1]
                m ^= lsb
            frontier = nxt & remaining & ~comp
            comp |= frontier
        remaining &= ~comp
        if comp & (comp - 1) == 0:
            independent += 1  # isolated vertex
        else:
            independent += solve_component(adj, comp)
    return n - independent


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR") or "/input"
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    name = None
    for entry in os.listdir(in_dir):
        if entry.endswith(".in"):
            name = entry
            break
    with open(os.path.join(in_dir, name), "rb") as fh:
        data = fh.read()
    nums = list(map(int, data.split()))
    pos = 0
    total = nums[pos]
    pos += 1
    answers = []
    for _ in range(total):
        n = nums[pos]
        m = nums[pos + 1]
        pos += 2
        adj = [0] * n
        for _ in range(m):
            u = nums[pos]
            v = nums[pos + 1]
            pos += 2
            adj[u] |= 1 << v
            adj[v] |= 1 << u
        answers.append(str(cover_size(n, adj)))
    os.makedirs(out_dir, exist_ok=True)
    out_name = name[:-3] + ".out"
    with open(os.path.join(out_dir, out_name), "w") as fh:
        fh.write("\n".join(answers))
        fh.write("\n")


if __name__ == "__main__":
    main()
