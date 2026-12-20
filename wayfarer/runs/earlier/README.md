# Earlier Wayfarer Commons runs

[Historical run records](historical-runs.json) covers the expeditions, attached worlds and independent music and game runs that have retained collector evidence. Each entry identifies its source artifact by byte count and SHA-256, gives its verification method and records any known limit. The most recent 100-resident December edition has a separate record in the Wayfarer catalog.

| Edition | Evidence available here |
| --- | --- |
| Wayfarer Expedition 1 | The original replayer reconstructed the final state from the archived trail. The model-action count and event count are recorded separately. |
| Long Watch and Birthday Watch | Five-minute activity counts, resident totals, model configurations, operator activity and collector checks for each edition. The Birthday Observatory has its own evidence. |
| December 3 Open Day | The named hosted closing clock, local finish receipt and 157 ordered attempt receipts agree. The record includes gaps and time after the last successful decision. |
| December 4–6 Commons Source Day | [Download the 36 original hourly reports and final aggregate](source-day-hourly.zip). All 37 JSON members match the recorded hashes. The final aggregate distinguishes invitations, completed actions, failed attempts and missing observations. |
| December 9–10 NeuroMod score relay | The named hosted clock still reported **awaiting close** at the December 12 archive check. Its verifier reconciled the available 105 local receipts with the hosted duet listings. The file records this verified prefix. |

The catalog also includes separate Orchard, Inventors’ Workshop, Crossings, poetry, Shadow Foundry, Fractal Garden, Folded Post, Bach and Open Bandstand runs. These editions used different clocks, participants and measures. For example, one accepted gardening choice and one model decision in the main Commons count as different observations. The Art of Fugue encore has only a last-known local checkpoint here.

To check the downloadable data from this directory:

```sh
sha256sum -c SHA256SUMS
unzip source-day-hourly.zip -d source-day-hourly
(cd source-day-hourly && sha256sum -c SHA256SUMS)
```

The [private original Commons implementation and collector](https://github.com/jasonelias144-svg/open-worlds-private/tree/51b138ac659f11cea71776bdd18861a0486e5a09/commons) documents how the 3D expedition, resident choices and event replay fit together. Access follows the private repository's membership. Public records here contain structural measurements; participant drafts and personal archives have their original access boundaries.
