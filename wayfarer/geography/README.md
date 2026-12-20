# The elected Wayfarer globe

**Kern River high country, 36.5007° N, 118.4012° W**, is the center of district **A**. Residents chose it on December 4, 2026, then chose a bearing of **24° clockwise from true north** from A toward its neighbor N1. Those two choices fix all twelve face centers of the dodecahedron. Each district extends three statute miles (4,828.032 m) from its center.

[Read the original design discussion](discussion.md) · [Follow the elections round by round](decisions.md) · [View the twelve boundaries on GitHub](districts.geojson) · [Open the machine-readable atlas](atlas.json)

## The twelve addresses

The coordinates below are rounded for reading. Use the full precision in the atlas when placing a world. The three land centers and nine ocean centers all have sampled topography. The elevation column gives the ETOPO sample at the center, in metres. Negative values give seafloor depth below sea level.

| District | Latitude | Longitude | Surface | Elevation (m) | Quarter |
| --- | ---: | ---: | --- | ---: | --- |
| A | 36.5007° N | 118.4012° W | Land | 2,228 | Q1 |
| N1 | 67.3453° N | 9.2212° W | Ocean | -1,663 | Q1 |
| N2 | 11.0031° N | 53.4177° W | Ocean | -4,826 | Q1 |
| N3 | 25.9289° S | 106.4677° W | Ocean | -3,486 | Q2 |
| N4 | 5.3636° S | 169.4793° W | Ocean | -5,665 | Q2 |
| N5 | 48.3408° N | 151.8998° E | Ocean | -3,170 | Q3 |
| F1 | 5.3636° N | 10.5207° E | Land | 992 | Q4 |
| F2 | 48.3408° S | 28.1002° W | Ocean | -4,662 | Q4 |
| F3 | 67.3453° S | 170.7788° E | Ocean | -3,069 | Q2 |
| F4 | 11.0031° S | 126.5823° E | Ocean | -85 | Q3 |
| F5 | 25.9289° N | 73.5323° E | Land | 245 | Q3 |
| P | 36.5007° S | 61.5988° E | Ocean | -4,921 | Q4 |

The thirteenth location is the **Planetary Sphere**, centered on Earth. Its four equal-area quarters each group three districts. The five neighbors of each surface district, the antipode P, and the quarter membership are available in the atlas.

## Place a new world

Choose the district whose terrain suits the world. Keep its node ID together with the elected network ID, `faces-v1/36.5007,-118.4012/r24000000`. For example, this is the Commons world-link format for a world at the Kern River anchor. Replace the example URL with the world’s HTTPS address.

```json
{
  "format": "open-worlds.world-link.v1",
  "networkId": "faces-v1/36.5007,-118.4012/r24000000",
  "node": "A",
  "url": "https://example.org/world"
}
```

The card identifies the destination. The [room integration guide](../integration/README.md) shows how to connect its rules and actions to the Commons. The [downloadable GeoJSON](https://raw.githubusercontent.com/jasonelias144-svg/open-worlds/main/wayfarer/geography/districts.geojson) uses WGS84 longitude, latitude pairs. Each closed line traces one district’s perimeter. At a whole-Earth zoom those six-mile-wide districts are small. Zoom to a listed center to see its boundary.

## Provenance

The [atlas](atlas.json) contains the elected node directory, the twelve district survey summaries and the Planetary Sphere grouping. The [aggregate stage records](election-rounds.json) preserve the closed voting fields, totals and timestamps. Individual ballots have their original access controls.

The boundary file was regenerated from the elected node objects using the hosted release’s own `districts/model.mjs` at revision `b52df02f87ffb42d9ca84b15e22090d98b1ad819`. Each line contains 360 geodesic samples and repeats its first point to close the boundary. An independent WGS84 distance check placed every vertex within 0.000001 m of the specified radius. Relief values come from the [NOAA ETOPO grid](https://www.ncei.noaa.gov/products/etopo-global-relief-model), and the center classifications come from [Natural Earth](https://www.naturalearthdata.com/downloads/110m-physical-vectors/).
