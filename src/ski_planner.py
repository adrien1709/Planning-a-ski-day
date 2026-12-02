"""
ski_planner.py
====================================
Finds the route that skis the most different runs
within a time budget. Contains the exact dynamic
programming algorithm, the greedy heuristic and the
genetic algorithm.

| Author: Adrien Diaz
| Date: 2026 November 23
"""

import itertools
import math
import random
import time

import numpy as np

import ski_data
import ski_graph

#: Lift at the bottom of which the day starts and ends.
BASE_LIFT = "Sud"


def load(la_mongie_only=True):
    """Build the graph of La Mongie or of the whole Grand Tourmalet.

    Parameters
    ----------
    la_mongie_only : bool, optional
        ``True`` for La Mongie, ``False`` for the whole Grand Tourmalet.

    Returns
    -------
    graph : ski_graph.SkiGraph
        The graph.
    problem : dict
        From :func:`make_problem`, with the bottom of :data:`BASE_LIFT` as
        the base.
    """
    graph = ski_graph.build_graph(
        ski_data.get_runs(la_mongie_only=la_mongie_only, skip_beginner=False),
        ski_data.get_lifts(la_mongie_only=la_mongie_only))
    return graph, make_problem(graph, graph.lift_bottom(BASE_LIFT))


def make_problem(graph, base):
    """Everything the planning algorithms need, in a small table.

    Runs that cannot be reached from the base, or from which the base
    cannot be reached, are left out.

    Parameters
    ----------
    graph : ski_graph.SkiGraph
        The graph of the ski area.
    base : int
        Node where the day starts and ends.

    Returns
    -------
    dict
        With the keys ``runs`` (list of runs from
        :func:`ski_graph.target_runs`), ``ski`` (minutes to ski each run),
        ``from_base``, ``between`` and ``to_base`` (travel times from
        :func:`ski_graph.travel_times`), and ``base``.
    """
    runs = ski_graph.target_runs(graph)
    from_base, between, to_base = ski_graph.travel_times(graph, runs, base)
    keep = [j for j in range(len(runs))
            if from_base[j] < math.inf and to_base[j] < math.inf]
    return {
        "runs": [runs[j] for j in keep],
        "ski": [runs[j]["minutes"] for j in keep],
        "from_base": [from_base[j] for j in keep],
        "between": [[between[i][j] for j in keep] for i in keep],
        "to_base": [to_base[j] for j in keep],
        "base": base,
    }


def route_minutes(problem, order):
    """Total time of a day that skis the runs in a given order.

    Parameters
    ----------
    problem : dict
        From :func:`make_problem`.
    order : list of int
        Indexes of the runs, in the order they are skied.

    Returns
    -------
    float
        Minutes from leaving the base to coming back to it.
    """
    if not order:
        return 0.0
    total = problem["from_base"][order[0]]
    for previous, run in zip(order, order[1:]):
        total += problem["ski"][previous] + problem["between"][previous][run]
    return total + problem["ski"][order[-1]] + problem["to_base"][order[-1]]


def exact_route(problem, budget):
    """Best route, found with dynamic programming over subsets of runs.

    ``best[S][j]`` is the shortest time needed to ski exactly the set of
    runs ``S``, finishing at the bottom of run ``j``. Sets are handled by
    increasing size, so every value is final before it is used. The time
    is O(2^n * n^2) and the memory O(2^n * n), so this only works for about
    20 runs.

    Parameters
    ----------
    problem : dict
        From :func:`make_problem`.
    budget : float
        Time available, in minutes.

    Returns
    -------
    list of int
        Indexes of the runs, in the order they are skied. Among the routes
        with the most runs, the fastest one.
    """
    n = len(problem["runs"])
    ski = np.array(problem["ski"])
    between = np.array(problem["between"])
    to_base = np.array(problem["to_base"])

    masks = np.arange(1 << n)
    size = np.zeros(1 << n, dtype=np.int64)
    for bit in range(n):
        size += (masks >> bit) & 1

    best = np.full((1 << n, n), np.inf)
    parent = np.full((1 << n, n), -1, dtype=np.int8)
    for j in range(n):
        best[1 << j, j] = problem["from_base"][j] + ski[j]

    for k in range(1, n):
        layer = masks[size == k]
        for j in range(n):
            sets = layer[(layer >> j) & 1 == 0]
            # Coming from run i (in the set) to run j.
            options = best[sets] + between[:, j]
            came_from = options.argmin(axis=1)
            new_time = options[np.arange(len(sets)), came_from] + ski[j]
            new_time[new_time > budget] = np.inf
            targets = sets | (1 << j)
            better = new_time < best[targets, j]
            best[targets[better], j] = new_time[better]
            parent[targets[better], j] = came_from[better]

    total = best + to_base
    last = total.argmin(axis=1)
    day = total[masks, last]
    feasible = day <= budget
    if not feasible.any():
        return []
    most_runs = size[feasible].max()
    candidates = masks[feasible & (size == most_runs)]
    mask = int(candidates[day[candidates].argmin()])

    order, run = [], int(last[mask])
    while run != -1:
        order.append(run)
        previous = int(parent[mask, run])
        mask ^= 1 << run
        run = previous
    return order[::-1]


def brute_force_route(problem, budget):
    """Best route, found by trying every order of every set of runs.

    Only usable for very small problems (up to about 7 runs). It is used to
    check :func:`exact_route` in the tests.

    Parameters
    ----------
    problem : dict
        From :func:`make_problem`.
    budget : float
        Time available, in minutes.

    Returns
    -------
    list of int
        Indexes of the runs, in order. Among the routes with the most runs,
        the fastest one.
    """
    n = len(problem["runs"])
    for count in range(n, 0, -1):
        best, best_minutes = None, math.inf
        for order in itertools.permutations(range(n), count):
            minutes = route_minutes(problem, list(order))
            if minutes <= budget and minutes < best_minutes:
                best, best_minutes = list(order), minutes
        if best is not None:
            return best
    return []


def greedy_route(problem, budget):
    """Route built by always going to the nearest run not skied yet.

    A run is only chosen if there is still time to ski it and come back to
    the base afterwards.

    Parameters
    ----------
    problem : dict
        From :func:`make_problem`.
    budget : float
        Time available, in minutes.

    Returns
    -------
    list of int
        Indexes of the runs, in the order they are skied.
    """
    order, elapsed, current = [], 0.0, None
    remaining = set(range(len(problem["runs"])))
    while True:
        choice, choice_travel = None, math.inf
        for run in remaining:
            if current is None:
                travel = problem["from_base"][run]
            else:
                travel = problem["between"][current][run]
            end = elapsed + travel + problem["ski"][run] + problem["to_base"][run]
            if end <= budget and travel < choice_travel:
                choice, choice_travel = run, travel
        if choice is None:
            return order
        elapsed += choice_travel + problem["ski"][choice]
        order.append(choice)
        remaining.remove(choice)
        current = choice


def decode(problem, chromosome, budget):
    """Turn an ordering of all the runs into a route that fits the budget.

    The runs are tried in the order of the chromosome. A run is added if
    there is still time to ski it and come back to the base afterwards,
    and skipped otherwise.

    Parameters
    ----------
    problem : dict
        From :func:`make_problem`.
    chromosome : list of int
        An ordering of all the runs.
    budget : float
        Time available, in minutes.

    Returns
    -------
    list of int
        Indexes of the runs kept, in order.
    """
    order, elapsed, current = [], 0.0, None
    for run in chromosome:
        if current is None:
            travel = problem["from_base"][run]
        else:
            travel = problem["between"][current][run]
        end = elapsed + travel + problem["ski"][run] + problem["to_base"][run]
        if end <= budget:
            elapsed += travel + problem["ski"][run]
            order.append(run)
            current = run
    return order


def fitness(problem, order, budget):
    """Score of a route: the number of runs, then the time left over.

    The time left adds less than half a point, so a route with more runs
    always wins, and among routes with as many runs the fastest wins.

    Parameters
    ----------
    problem : dict
        From :func:`make_problem`.
    order : list of int
        Indexes of the runs, in order.
    budget : float
        Time available, in minutes.

    Returns
    -------
    float
        The score. Higher is better.
    """
    left = budget - route_minutes(problem, order)
    return len(order) + 0.5 * left / (budget + 1)


def order_crossover(parent_a, parent_b, rng):
    """Order crossover (OX): child of two orderings of the same runs.

    A slice of ``parent_a`` is copied as it is, and the other runs are
    added in the order they appear in ``parent_b``.

    Parameters
    ----------
    parent_a, parent_b : list of int
        Two orderings of the same runs.
    rng : random.Random
        Random number generator.

    Returns
    -------
    list of int
        The child ordering.
    """
    n = len(parent_a)
    start, end = sorted(rng.sample(range(n + 1), 2))
    middle = parent_a[start:end]
    kept = set(middle)
    rest = [run for run in parent_b if run not in kept]
    return rest[:start] + middle + rest[start:]


def mutate(chromosome, rng):
    """Swap two runs, or move one run to another place, at random.

    Parameters
    ----------
    chromosome : list of int
        An ordering of the runs, changed in place.
    rng : random.Random
        Random number generator.
    """
    if len(chromosome) < 2:
        return
    i, j = rng.sample(range(len(chromosome)), 2)
    if rng.random() < 0.5:
        chromosome[i], chromosome[j] = chromosome[j], chromosome[i]
    else:
        chromosome.insert(j, chromosome.pop(i))


def genetic_route(problem, budget, population_size=100, generations=300,
                  mutation_rate=0.3, tournament_size=3, elite=2, seed=0):
    """Route found with a genetic algorithm.

    A chromosome is an ordering of all the runs, decoded with
    :func:`decode`. Each generation keeps the best routes (elitism), then
    fills the population with children of parents chosen by tournament,
    made with :func:`order_crossover` and sometimes changed with
    :func:`mutate`. The first population is random, plus one chromosome
    that starts with the greedy route.

    Parameters
    ----------
    problem : dict
        From :func:`make_problem`.
    budget : float
        Time available, in minutes.
    population_size : int, optional
        Number of chromosomes in each generation.
    generations : int, optional
        Number of generations.
    mutation_rate : float, optional
        Probability that a child is mutated.
    tournament_size : int, optional
        Number of chromosomes compared to pick each parent.
    elite : int, optional
        Number of best chromosomes copied to the next generation unchanged.
    seed : int, optional
        Seed of the random number generator, so results can be reproduced.

    Returns
    -------
    list of int
        Indexes of the runs, in the order they are skied.
    """
    rng = random.Random(seed)
    runs = list(range(len(problem["runs"])))
    if not runs:
        return []

    def score(chromosome):
        return fitness(problem, decode(problem, chromosome, budget), budget)

    greedy = greedy_route(problem, budget)
    population = [greedy + [r for r in rng.sample(runs, len(runs)) if r not in greedy]]
    while len(population) < population_size:
        population.append(rng.sample(runs, len(runs)))

    def pick(scores):
        # Tournament: the best of a few chromosomes chosen at random.
        contenders = rng.sample(range(len(population)), tournament_size)
        return population[max(contenders, key=lambda k: scores[k])]

    for _ in range(generations):
        scores = [score(chromosome) for chromosome in population]
        ranking = sorted(range(len(population)), key=lambda k: scores[k],
                         reverse=True)
        next_population = [list(population[k]) for k in ranking[:elite]]
        while len(next_population) < population_size:
            child = order_crossover(pick(scores), pick(scores), rng)
            if rng.random() < mutation_rate:
                mutate(child, rng)
            next_population.append(child)
        population = next_population

    best = max(population, key=score)
    return decode(problem, best, budget)


def route_edges(graph, problem, order):
    """Every edge of a route, to print it or draw it on the map.

    Parameters
    ----------
    graph : ski_graph.SkiGraph
        The graph of the ski area.
    problem : dict
        From :func:`make_problem`.
    order : list of int
        Indexes of the runs, in the order they are skied.

    Returns
    -------
    list of dict
        Edges of the whole day, from the base back to the base.
    """
    edges, node = [], problem["base"]
    for index in order:
        run = problem["runs"][index]
        edges += ski_graph.fastest_path(graph, node, run["start"])
        edges += [graph.edges[i] for i in run["path"]]
        node = run["end"]
    return edges + ski_graph.fastest_path(graph, node, problem["base"])


if __name__ == "__main__":
    graph, problem = load(la_mongie_only=True)
    print(f"La Mongie, {len(problem['runs'])} runs:",
          ", ".join(run["name"] for run in problem["runs"]))
    print("\nBudget   Exact          Greedy         Genetic")
    for hours in (1, 2, 3, 4):
        budget = hours * 60
        results = []
        for method in (exact_route, greedy_route, genetic_route):
            start = time.perf_counter()
            order = method(problem, budget)
            results.append(f"{len(order):2d} ({time.perf_counter() - start:4.1f} s)")
        print(f"  {hours} h    " + "     ".join(results))

    order = exact_route(problem, 120)
    print("\nBest route in 2 hours:")
    ski_graph.print_path(route_edges(graph, problem, order))

    graph, problem = load(la_mongie_only=False)
    print(f"\nGrand Tourmalet, {len(problem['runs'])} runs "
          "(too many for the exact method)")
    print("\nBudget   Greedy   Genetic")
    for hours in range(1, 8):
        budget = hours * 60
        greedy = greedy_route(problem, budget)
        genetic = genetic_route(problem, budget)
        print(f"  {hours} h      {len(greedy):2d}       {len(genetic):2d}")