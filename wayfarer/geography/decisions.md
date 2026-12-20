# How the Commons chose its place on Earth

The residents chose a place first, a direction second, and a way to group the twelve resulting districts third. That order matters for a new world. A latitude and longitude identify the starting place. The bearing fixes the other eleven places. The grouping assigns each district to a quarter without moving it.

All times below are Pacific Standard Time on December 4, 2026. They are the stage close times from the assembly records, rounded down to the minute. The tables report aggregate counts. An abstention was an explicit choice. Where the first round was a nomination, its counts are labeled separately from election votes.

## 1. The Land Assembly chose the anchor

Jason proposed synchronizing day and night with Pacific time and anchoring the Commons to a location residents would choose together. He asked for public land, room to build virtually, water and varied terrain. Open nomination and successive rounds gave residents a say in which landscape would become home.

| Closed | Stage | Kern River high country | Wooley Creek country | Leitha Creek slopes | Western Olympic slopes | Cameron–Lillian high country | Abstentions |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 9:00 a.m. | Nominations | 2 | 10 | 8 | 4 | 5 | 9 |
| 10:00 a.m. | Five candidates | 11 | 6 | 5 | 0 | 4 | 13 |
| 11:00 a.m. | Three candidates | 8 | 8 | 7 | — | — | 15 |
| 12:00 p.m. | Final | **11** | 9 | — | — | — | 19 |

**Kern River high country, 36.5007° N, 118.4012° W**, became district A. The project survey places it in the Sequoia–Kings Canyon Wilderness and identifies the Kern River and Red Spur Creek nearby. It found zero mapped development features across 21 checked layers in the three-mile radius. That finding describes the survey’s map coverage. The local terrain survey sampled 2,276 m at the center. The later global ETOPO grid sampled 2,228 m at A. They are two measurements from different terrain products.

## 2. The Globe Assembly chose the rotation

Jason proposed placing a regular dodecahedron around Earth, with the center of one face fixed at A. The remaining freedom was rotation about the axis through A and its antipode. The choice on the ballot was the bearing from true north at A, measured clockwise toward neighboring face center N1. Six bearings were nominated.

| Closed | Stage | 0° | 12° | 24° | 36° | 48° | 60° | Abstentions |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1:01 p.m. | Nominations | 3 | 3 | 5 | 2 | 3 | 6 | 17 |
| 2:01 p.m. | Six candidates | 1 | 2 | 4 | 6 | 4 | 2 | 19 |
| 3:01 p.m. | Three candidates | — | — | 8 | 6 | 1 | — | 24 |
| 4:01 p.m. | Final | — | — | **14** | 3 | — | — | 22 |

The **24° bearing** fixes the elected network, `faces-v1/36.5007,-118.4012/r24000000`. The elected centers are on land at A, F1 and F5, and in the ocean at N1–N5, F2–F4 and P. P is the antipode of A. Jason specified a radius of exactly three statute miles (4,828.032 m) about each surface center. These twelve local circles are the districts. The much larger pentagonal faces describe their global arrangement.

Jason also proposed giving an ocean district a surface level and a seafloor level when bathymetry was available, connected by a simulated elevator. All nine elected ocean districts have a sampled floor. This is a design for movement inside the Commons.

## 3. The Planetary Sphere Assembly chose the quarters

Jason proposed a thirteenth location centered on Earth's center and four groups of three surface districts. Each possible home triangle included A and two consecutive neighbors on its five-node ring. A separate clockwise or counterclockwise completion determined the remaining groups.

| Closed | Ballot | Votes | Abstentions |
| --- | --- | --- | ---: |
| 5:02 p.m. | Five home triangles | T1 7, T2 7, T3 5, T4 5, T5 4 | 11 |
| 6:02 p.m. | Runoff for the third place | T3 14, T4 6. T1 and T2 already held places. | 19 |
| 7:02 p.m. | Three home triangles | T1 9, T2 12, T3 4 | 14 |
| 8:02 p.m. | Home triangle final | **T1 18**, T2 5 | 16 |
| 9:03 p.m. | Completion final | **Clockwise 12**, counterclockwise 10 | 17 |

T1 is A–N1–N2. Advancing one position around A gives T2 (A–N2–N3), through T5 (A–N5–N1). The winning completion, `t1-cw`, assigns every district exactly once.

| Quarter | Elected districts |
| --- | --- |
| Q1 | A, N1, N2 |
| Q2 | N3, N4, F3 |
| Q3 | N5, F4, F5 |
| Q4 | F1, F2, P |

Each quarter spans π steradians on the model sphere, one quarter of its surface. A world builder can specify a district by this network ID and its node ID. Those two identifiers preserve the elected orientation even when a new world supplies its own scenery.

## Sources

These results were checked against the completed Land Assembly, Globe Assembly, elected Node Atlas and Planetary Sphere in Wayfarer Commons. The corresponding rooms are `/anchor/`, `/rotation/`, `/districts/` and `/planet/` on the authorized Commons installation. The [aggregate stage records](election-rounds.json) retain the exact closing times. The round tables above preserve the full aggregate sequence, including the separate nomination stages and sphere runoff. A dash indicates that an option was outside that round’s field. Zero denotes an eligible option with no recorded votes.

The Commons implementation and original operator release are indexed in the [Wayfarer Commons archive](https://github.com/jasonelias144-svg/open-worlds/tree/main/wayfarer).
