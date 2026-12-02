# How Many Runs Can You Ski in a Day?
**[Documentation](https://adrien1709.github.io/Planning-a-ski-day/)** · CSCI 310 Final Project
Github username: adrien1709
Repository name: Planning-a-ski-day

When I ski a resort I don't know well, I spend the first lift ride trying to figure out how to see as much of the mountain as possible before the lifts close. This project answers that question with algorithms.

Given a ski area, a starting point at the base and a time budget, the program finds the route that skis the largest number of different runs and gets back to the base before time runs out.

<p align="center">
  <img src="images/la_mongie_map.png" alt="La Mongie ski area: runs and lifts" width="700">
</p>

## The problem

Skiing a run a second time earns nothing, so the algorithm has to remember which runs it has already done. This makes the problem a version of the orienteering problem, which is NP-hard: with n runs there are 2<sup>n</sup> possible sets of runs to consider.

- With 20 runs, that is about 1 million sets. An exact algorithm can handle it.
- - With 34 runs, that is about 17 billion sets, and the exact method's tables would need several terabytes of memory.

So the project works on two ski areas in the French Pyrenees:

| Ski area | Runs | Method |
|---|---|---|
| La Mongie | 17 | Exact algorithm (the true optimum) |
| Grand Tourmalet (La Mongie + Barèges) | 34 | Heuristics |

La Mongie is part of the Grand Tourmalet, so I can check how good the heuristics are on La Mongie, where I know the right answer, before trusting them on the whole ski area.

## Data

All the data comes from [OpenSkiMap](https://openskimap.org), which processes [OpenStreetMap](https://www.openstreetmap.org) ski data and publishes it as GeoJSON:

- Runs: https://tiles.openskimap.org/geojson/runs.geojson
- Lifts: https://tiles.openskimap.org/geojson/lifts.geojson
- Ski areas: https://tiles.openskimap.org/geojson/ski_areas.geojson

For La Mongie, I kept the downhill runs east of the Col du Tourmalet and removed the lifts that are no longer in service. I also removed the Pic du Midi cable cars, the Hôtellerie des Laquets cable car, and La Verte, a freeride route that can only be reached from them. The beginner runs (Baby, Plaine, Turon 2, Fusée, Vallée des Indiens, Adour) stay in the graph, because some of them are the only way between two parts of the ski area, but they don't count as runs to ski. Runs shorter than 100 m on the La Mongie side (small bits of Bareges runs) and runs that cannot be reached from the base are not counted, which leaves 17 runs.

## How it works

### 1. Building the graph

The ski area becomes a directed graph:

- **Nodes** are the places where you can switch between runs and lifts. Runs and lifts are drawn as separate lines in OpenStreetMap and don't always touch, so points less than 40 m apart are merged into one node.
- **Edges** are runs (going downhill) and lifts (going uphill). A run is cut into pieces where another run or a lift joins it halfway down, so that you can switch there.
- **Flat links** are added where the data has gaps, for example at the bottom of the ski area, where runs end on a flat snow area and the lifts start a bit further away. The bottom of each run and the top of each lift are linked to every lift that starts less than 250 m away, and runs that lead nowhere are linked to the nearby runs and lifts.
- **Weights** are durations in minutes: run length divided by an average speed that depends on difficulty, and lift length divided by the lift speed plus a waiting time.

The data gives the length of every run and lift, but not how long they take, so the speeds below are assumptions based on typical values. They are parameters in the code and can be changed.

| Edge | Default speed |
|---|---|
| Green and blue runs | 20 km/h |
| Red runs | 25 km/h |
| Black runs | 30 km/h |
| Chairlifts | 2.5 m/s |
| Drag lifts and platters | 2.5 m/s |
| Magic carpets | 0.5 m/s |
| Flat links | 5 km/h |
| Waiting time at each lift | 3 min |

Example: fastest way from the bottom of the Sud chairlift to the top of the Pourteilh chairlift, found with Dijkstra.

<p align="center">
  <img src="images/dijkstra_example.png" alt="Fastest path found with Dijkstra" width="600">
</p>

### 2. The algorithms

| Algorithm | Role | Complexity |
|---|---|---|
| Kosaraju | Checks which parts of the ski area can reach each other | O(V + E) |
| Dijkstra | Travel time from the end of each run to the start of every other run | O(E log V) per run |
| Dynamic programming over subsets | Exact optimal route on La Mongie | O(2<sup>n</sup> · n<sup>2</sup>) |
| Greedy | Always go to the nearest run not skied yet | Fast, no guarantee |
| Genetic algorithm | Evolves a population of routes over many generations | Slower, usually much better than greedy |

**Dijkstra** shrinks the full graph into a small table of travel times between runs. This does not lose the optimum: any real route can be read as the sequence of runs it skis for the first time, and the shortest paths between them can only be faster.

**The exact algorithm** is similar to the Held-Karp algorithm for the traveling salesman problem. `best[S][j]` is the shortest time needed to ski exactly the set of runs `S` and finish at the bottom of run `j`. States that already exceed the time budget are dropped as soon as they appear.

**The greedy algorithm** does what a skier improvising would do. It is very fast but can get stuck on one side of the ski area.

**The genetic algorithm** represents a route as an ordering of all the runs. To turn it into a route, the runs are tried in that order and kept only if there is still time to ski them and get back to the base. The fitness is the number of runs, then the time left over. Each generation keeps the two best routes, and builds the others from parents chosen by tournament, with order crossover and swap or insertion mutations. The first population is random, plus one route that starts like the greedy one, so the genetic algorithm can never do worse than the greedy one. With 100 routes, 300 generations and a fixed random seed, it runs in about a second and always gives the same result.

## Results

### Optimal route on La Mongie

<p align="center">
  <img src="images/route_la_mongie.png" alt="Optimal route on La Mongie" width="700">
</p>

With a 2-hour budget, starting and ending at the bottom of the Sud chairlift, the best route skis 12 of the 17 runs.

### Runs skied vs. time budget

<p align="center">
  <img src="images/runs_vs_budget.png" alt="Runs skied vs. time budget" width="600">
</p>

With 1 hour, the greedy method skis only 3 runs where the optimum skis 7. The gap shrinks as the budget grows: with 4 hours, the optimum skis all 17 runs and the greedy method 16.

### Why the exact method stops at about 20 runs

<p align="center">
  <img src="images/exact_runtime.png" alt="Running time of the exact algorithm" width="600">
</p>

The running time is measured on 6 to 20 runs taken from the Grand Tourmalet. It roughly doubles with each extra run, from about a millisecond to about 3 seconds, as expected for an O(2^n · n^2) algorithm. Past 20 runs, the tables no longer fit in the memory of a laptop.

### Heuristics vs. optimum

On La Mongie, where the optimum is known:

| Budget | Exact (optimum) | Greedy | Genetic |
|---|---|---|---|
| 1 h | 7 | 3 | 7 |
| 2 h | 12 | 9 | 12 |
| 3 h | 15 | 12 | 15 |
| 4 h | 17 | 16 | 17 |

The exact method takes about 1 second, the greedy one a few milliseconds, and the genetic one about 1 second. The genetic algorithm finds the optimum for every budget, while the greedy one loses up to 4 runs.

<p align="center">
  <img src="images/heuristics_comparison.png" alt="Greedy and genetic methods compared to the optimum" width="800">
</p>

### Grand Tourmalet

On the whole Grand Tourmalet, the exact method cannot run, so the two heuristics are compared to each other:

| Budget | Greedy | Genetic |
|---|---|---|
| 1 h | 3 | 6 |
| 2 h | 8 | 10 |
| 3 h | 12 | 13 |
| 4 h | 15 | 18 |
| 5 h | 20 | 22 |
| 6 h | 22 | 25 |
| 7 h | 26 | 29 |

The genetic algorithm beats the greedy one for every budget. Since it found the optimum every time on La Mongie, its routes are probably close to the best possible here too.

<p align="center">
  <img src="images/route_grand_tourmalet.png" alt="Best route found on the Grand Tourmalet in 4 hours" width="800">
</p>

## Author

Adrien Diaz