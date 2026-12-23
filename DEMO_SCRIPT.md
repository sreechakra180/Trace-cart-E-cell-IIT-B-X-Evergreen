# Demo script: TraceCart: Scan and Go Reconciliation

Video: [watch the video](https://sreechakra180.github.io/project-videos/trace-cart-e-cell-iit-b-x-evergreen/) (3:03, 1080p)

| Time | On screen | Narration |
|---|---|---|
| 0:00 | The problem, on the live console | In a Scan and Go shop, you scan items with your own phone and walk out. Some items leave without a scan. |
| 0:06 | The problem, on the live console | But stopping an honest shopper is worse than losing one item. TraceCart is built around that trade-off. |
| 0:13 | The problem, on the live console | This is the real console, playing public domain shop footage. |
| 0:18 | The quality gate | The first rule is: never judge bad video. The engine checks light, blur and tracking, and shows when the picture is good enough. |
| 0:26 | Matching a pick with a scan | Next, each item that was picked up is matched with a barcode scan from the phone. |
| 0:31 | Matching a pick with a scan | Version one and version two run on the same scenario, side by side, so you can see what changed. |
| 0:39 | What it can do | These are the main features. Three outcomes: matched, review or abstain. Quality gate that blocks alerts on poor video. ClockSync estimates the phone-to-camera time offset. |
| 0:50 | What it can do | Also: evidence packet with a configuration hash for each decision. Stress benchmark over simulated sessions. |
| 0:58 | Architecture | The design has five steps. Two streams come in: what the camera saw, and what the phone scanned. |
| 1:05 | Architecture | The quality gate can stop everything here. And a clock step repairs the time difference between phone and camera. |
| 1:13 | Architecture | Then a matcher finds the best pairs for the whole basket at once, not one item at a time. |
| 1:18 | Architecture | The policy gives one of three answers: matched, review, or abstain. Abstain means: I do not know, so I stay silent. |
| 1:27 | Architecture | Every decision is saved with its evidence and a hash of the settings, so it can be checked later. |
| 1:33 | Repairing the clocks | A phone clock can be wrong by a few seconds, and then honest scans look like theft. |
| 1:39 | Repairing the clocks | So every possible pair votes for a time shift. The shift that explains the most pairs wins. |
| 1:45 | Not sure? Then do nothing | If only one pair supports a big shift, it could be chance. The code marks it as suspected, and never accuses anyone on it. |
| 1:54 | Matching the whole basket | The matcher is the Hungarian algorithm. Each item also gets a private option called no match, at a fixed cost. |
| 2:01 | Matching the whole basket | Without it, an honest item could be forced onto the scan of a neighbour, and look like a swapped barcode. |
| 2:08 | Tests | There are fifty five tests, for the clock step, the edge cases, the pipeline and the security of the server. All pass. |
| 2:17 | Results, from simulated sessions | In three thousand simulated sessions, honest shoppers wrongly stopped fell from twenty four percent to under one percent. |
| 2:24 | Results, from simulated sessions | At the same time, it flagged more of the unscanned items. These are simulations, not a shop. |
| 2:31 | What a reviewer should know | Three limits. The headline numbers are simulated, so a real shop will behave differently. |
| 2:37 | What a reviewer should know | The phone scans that go with the real footage are synthetic. |
| 2:41 | What a reviewer should know | And one camera view is assumed. Crowds make the gate abstain more often. |
| 2:46 | Run it yourself | To run it yourself, there are three commands. You find them in the README. |
| 2:51 | Run it yourself | Its status today: completed, live tested locally; benchmark figures are simulated. |
| 2:57 | Closing card | The next step is a pilot, with one fixed camera and real scan logs. |

<!-- detailed-video:end -->
