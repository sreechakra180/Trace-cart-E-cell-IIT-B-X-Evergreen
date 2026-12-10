# TraceCart: National Finals Briefing

Read this once tonight and once in the morning. Everything here was checked against the code and the benchmark run on 9 Dec 2026.

---

## 1. TraceCart in 30 seconds (say this first)

> "In Mobile Scan & Go, the shopper scans items with their own phone and walks out. The store has two records of the visit: **the camera** sees items going into the basket, and **the phone** sends a list of scanned barcodes. Loss happens in the gap between the two lists.
> TraceCart reconciles the two lists, item by item. For every item it gives one of three answers:
> - **MATCHED**: paid.
> - **REVIEW**: a clear, explainable mismatch, so a staff member checks gently.
> - **ABSTAIN**: the video is too poor to be sure, so we stay quiet.
>
> We built it around one rule: **never accuse an honest shopper because of a technical glitch.**"

## 2. The problem nobody else will mention: the phone clock

This is your attention-grabber. Explain it slowly.

- The **pick time** comes from the store camera, whose clock is synced to the store server.
- The **scan time** comes from the **customer's phone**. Its clock is not under the store's control.
- Every simple matcher asks one question: "was there a scan within N seconds of the pick?" That quietly assumes both clocks agree.
- Sometimes they don't:
  - A phone with automatic time turned off drifts by seconds or minutes.
  - An app that logs **local time without a timezone** gets read as UTC. In India that is an offset of exactly **5 h 30 min** (19,800 s).
  - Phones in in-store dead zones queue scans and upload them later.
- If the phone is just **15 seconds** off, every item looks unscanned, and the honest shopper is stopped as a thief. It looks like a vision error, but it's a clock error. It is per-phone, so store-level dashboards average it away. Nobody sees it.

**We found this bug in our own first version.** That is a strong line: "We were about to ship the same flaw."

### Our fix: ClockSync (`src/tracecart/clocksync.py`)

> "Clocks can be wrong, but the **rhythm of a basket** cannot. If items go into the basket at 10 s, 24 s and 41 s on the camera, and the phone says 1,010 s, 1,025 s and 1,041 s, then one single shift explains all three. We find that shift by voting: every plausible (item, scan) pair votes for an offset, and the offset with the most agreeing items wins (a 1-D Hough transform / RANSAC). Then we match on the corrected clock."

Safety rules (judges will ask):
1. We correct only if **at least 2 items agree** and the shift explains **more items than doing nothing**.
2. Only **visually compatible** pairs can vote. A banana scan cannot vote for a bottle.
3. If only one pair suggests a big shift, we don't correct and we **don't accuse** (rule R23, ABSTAIN, logged for diagnostics).
4. The estimated offset and how many items agreed are written into **every evidence packet**, so an auditor can check it.
5. It needs no calibration and no hardware. It is pure software, about 1.5 ms per basket.

### Second fix tonight: session-close reconciliation (rules R14 / R24)

A time window answers "was it scanned **near** the pick?" The store cares whether it was **paid for**. At checkout, any scan line no item has claimed is offered to unmatched items, if the product type is compatible.
- A yogurt scanned 35 s late at the end of the aisle is paid, so **MATCHED (R14)**.
- If the basket has more items of a kind than scan lines, it is short by at least one line. We can't tell which item is missing, so we recommend a **gentle basket check at exit, not an item accusation (R24)**.

### Third fix tonight: "no match" is a valid answer in the matcher

The Hungarian algorithm was being forced to give every item *some* scan when it could. Sometimes that pushed an honest item onto a neighbour's scan of a **different product**, which looked like a barcode swap. Now each item has a private "leave unmatched" option at the acceptance threshold, so a real pair is chosen only when it is genuinely better than no pair. This is a standard gated-assignment trick (dummy columns). Fake swap flags on honest baskets dropped 4×.

## 3. The numbers to memorise

Stress benchmark: **3,000 simulated store visits, 11,492 items**, seed 7. Every system is scored on the **same** sessions. **This is SIMULATED; always say so.**

| | TraceCart v1 (before) | **TraceCart v2 (now)** |
|---|---|---|
| Honest shoppers wrongly stopped | 24.4% | **0.7%** (95% CI 0.5–1.2%) |
| Unscanned items flagged | 81.7% | **86.0%** |
| Unscanned items flagged *when the video was clear* | 91.2% | **96.0%** |
| Barcode swaps flagged | 72.0% | **70.2%** (a 10 s timestamp window: 12.4%) |
| Abstain (stay quiet, unclear video) | 9.6% | **4.4%** |
| Engine time per basket | | **about 1.5 ms** on a laptop CPU |

One-liners:
- "Under the clock conditions we simulated, the old engine stopped **1 in 4** honest shoppers. TraceCart v2 stops **about 1 in 140**, while catching **more** theft, not less."
- "Every timestamp matcher hits **100%** honest shoppers stopped once the phone is 20 s off. Ours stays at **about 0–3%** all the way to a 5.5-hour timezone bug." (Show the chart in the Results section.)
- "Against the usual approach, a detector plus a 10 s scan window, it is **29.0% vs 0.7%** honest shoppers sent to review."
- "We also tried the obvious fix, using server arrival time instead of phone time. Network delays make that worse: about 40% of honest shoppers stopped in our simulation."

Honest caveat: say it before they ask.
> "The clock-skew mix in our simulation is an assumption. We list every assumption on screen. That's why we also show the sweep at fixed skews. And because every packet records the estimated offset, a pilot store would **measure the real skew distribution for free** in week one."

### Real-data evidence (added 2026-12-10, 01:00 to 01:30)

| Test | Data | Result |
|---|---|---|
| **Picks on a real store camera** | MERL Shopping Dataset, 8 **test** videos (subjects 27 to 34), human-labelled. Tuned only on training videos 1_1, 2_1, 3_1 | **84 of 100** labelled picks found, **77%** of our picks correct (F1 0.80), median pick-time gap **0.9 s** (56% within 1 s, 90% within 3.6 s) |
| **Gate threshold on labelled photos** | 1,500 COCO val2017 photos with grocery or bag objects, 6,403 human boxes, 11,206 YOLOv8n detections | Detections the gate accepts are right **76.1%** of the time (CI 74.2 to 77.8%); the ones it rejects (0.25 to 0.45) only **41.9%** |
| **Light and sharpness checks** | 500 of those photos, darkened / over-exposed / blurred past the thresholds | Objects found falls from **25.3%** to 19.0% (dark), 10.9% (glare), 8.3% (blur) |
| **Real store footage** | 8 public-domain supermarket videos, 8 min 30 s, 7,654 frames, 15,075 boxes | **2 of 212 shots** pass the gate. Main reasons: detector unsure (92%), track broken (87%) |
| **Benchmark stability** | 10 more seeds, 30,000 simulated visits, 114,113 items | TraceCart honest-stopped **0.5 to 0.9%** in every seed; 10 s window **26.5 to 29.2%**. Worst TraceCart seed beats best window seed |

How to say it:
- "We did not just simulate. On MERL's real store camera, labelled by humans, our OpenCV pick detector, **no deep learning**, finds 84 of 100 picks on videos it was never tuned on, and its pick time is within a second of the human label half the time. That timing is what ClockSync and matching run on."
- "The gate's 0.45 confidence line is not a guess: above it, detections are right 76% of the time; just below it, 42%."
- "Crowds do **not** make the detector less accurate (we measured it). The one-person check exists to tie an item to **one shopper**."

## Pitch deck

`deck/TraceCart_Finals.pptx`, 12 slides, about 7 minutes. Builds and both videos start automatically; just click to the next slide. Speaker notes on every slide. Story: problem → **without TraceCart** (clock error looks like theft, 29.0%) → **with TraceCart** (ClockSync, 0.7%) → how it works (rig video) → real store camera (MERL video) → evidence gate → features → results → skew sweep → what is real → why us + pilot ask. The deck file contains the MERL clip: keep it on this laptop, don't upload it publicly.

## 4. Demo script (about 4 minutes)

Before going on stage (needs no internet):
```
cd "D:\all projects\ecell x iit b"
python -m uvicorn app.server:app --host 127.0.0.1 --port 8000
```
Open **http://localhost:8000**. Keep a phone video of the demo as a backup.

The page is one scroll, top to bottom. No tabs.

1. **Real footage (top, dark band)**: "This is real public-domain supermarket video. YOLOv8n with ByteTrack ran on this laptop, frame by frame: those are the live boxes and track IDs. On the right is our evidence gate scoring each shot. Watch the strip under the video: green shots pass, brown shots fail. **Only 2 of 23 shots are good enough to accuse anyone.** In every other shot TraceCart stays silent. A system without this gate would judge all 23." Click a brown shot with 3 people (around 5 s) to show the red crosses: *people in view 3, confidence 0.44*. 45 s.
1b. **Labelled test (light section)**: point at the bar chart: "brown bars are what the gate rejects, green what it accepts. Above our line detections are right 76% of the time, below it 42%." Then the four-photo strip: "dark, glare, blur: the detector misses most items, so we refuse to judge." 30 s.
1c. **Real picks (MERL, dark band)**: "This is a real store camera from Mitsubishi Electric Research Labs, with every reach labelled by people. The dashed box is our shelf zone; when it lights up, a hand is in the shelf; the yellow line is the hand's path; when it leaves, we record the pick time. Bottom: human labels against our picks. On eight unseen test videos we find 84 of 100." Click "Shopper 34" (14 of 15). 45 s.
   On screen it now follows the **item**, not the person: after the hand leaves, a red box marks **"Item taken from here"** (the shelf compared before and after the reach) and a yellow box follows **the item in the hand**. 65 of 109 picks left a visible gap; the rest were touches or hidden gaps. This "where" is **shown, not scored**: MERL has no labels for which product was taken.
2. **Pick, bag, scan (second dark band)**: "Fixed overhead camera on our test rig. OpenCV detects and tracks the bottle, the dashed zones turn its path into a shelf-to-bag event, light and sharpness are **measured on the item's own pixels**, then the engine pairs it with the scan: **Matched**." Click **Shopper did not scan it**: the same video now ends in **Review, rule R20**, with the text *this does not establish intent*. "Everything you just saw ran live when I clicked." 40 s.
3. **Same basket, two systems (S09 opens by default)**: "Left: the usual approach every prototype uses, detector plus nearest scan within 5 seconds. Right: TraceCart on the identical events. The shopper scanned all 4 items, but their phone clock is 47 s slow. The usual approach stops **3 of 4 honest items**. TraceCart found the clock 46 s behind, agreed by 4 of 4 items, and matched all of them. In the timeline, hollow dots are where the phone stamped the scans, black dots are after ClockSync." 60 s.
4. **Phone logs IST as UTC**: "5.5 hours off. The usual approach stops 4 of 4 honest items. We correct the clock and **the one item that really wasn't scanned is still flagged**. Correcting the clock never hides a loss." 30 s.
5. **Dark, crowded video**: "The usual approach sends this shopper to review on unusable video. We say *no alert*." 15 s.
6. **Build your own basket**: hand it to the judges. Click **+5.5 h**, then click an item until it says *not scanned*. 30 s.
7. **Results (simulated, labelled as such)**: the grey lines shoot to 100% as the clock drifts, our green line stays at the bottom. Honest shoppers sent to review: **29.0% for the 10 s window vs 0.7% for TraceCart**. Say the trade-off before they ask: "We flag a bit fewer unscanned items, 86% vs 93%, because we refuse to alert when the video can't prove it." 30 s.
8. Click any row in the side-by-side table to open its **evidence packet** (config hash, cost terms, clock offset). "Every decision is auditable." 15 s.
9. Finish on **What is real on this page** at the bottom. Judges trust a team that labels its own simulations.

Use the words: *verification*, *mismatch*, *unpaid item*. **Never say *thief*, *caught* or *shoplifter* about a person.**

## 5. What is built (honest status)

| Part | Status |
|---|---|
| Reconciliation engine: cost model (time, zone, product class, quantity), Hungarian one-to-one matching, ambiguity margins | **Real, tested** |
| Decision policy: MATCHED / REVIEW / ABSTAIN / INFO with rule IDs (R01–R40, plus R14, R23, R24 added tonight) | **Real, tested** |
| Evidence quality gate (light, blur, crowding, track continuity) | **Real, tested** |
| Sealed evidence packets (SHA-256 config hash) | **Real** |
| **ClockSync** (phone clock skew) | **Real, new tonight, tested** |
| Matcher "leave unmatched" option (no forced cross-product pairs) | **Real, new tonight, tested** |
| **Session-close reconciliation + basket count deficit** | **Real, new tonight, tested** |
| **Stress benchmark (3,000 sessions, 6 systems)** | **Real code, SIMULATED data** |
| **Live console** (`/`): Scenarios, Clock-Skew Lab, Benchmark | **New tonight; every number comes from the engine** |
| Computer vision front end | **Prototype.** OpenCV MOG2 background subtraction plus centroid tracking runs live on the rendered test-rig clip (`/api/proof/rig`). Light and sharpness are now measured on each detection's pixels (before tonight they were never measured, so every video event abstained). |
| Real-footage proof | **Real video, real detector.** `scripts/detect_real.py` ran YOLOv8n (COCO, pretrained, not fine-tuned) + ByteTrack in a separate venv `.venv-vision` on a public-domain U.S. Marine Corps commissary video from Wikimedia Commons. Output is `app/static/media/kadena_detections.json`, served at `/api/proof/real`. This footage has **no scan data**: it proves the detector and the evidence gate, not matching. |
| Video upload (`/legacy`) | Runs real OpenCV on your clip, but the **scan line is synthetic**, so it always matches |
| Tests | **54 passing** (`python -m pytest tests -q`) |

### Landmines: do not say or show these
- **Don't present the `/legacy` dashboard scenario panels.** They were a design mock-up with invented text ("cart load-cells", "depth cloud", rule "R08" which doesn't exist). I added a warning banner to that page, and `/` now opens the live console.
- **Don't claim** "<0.15% false interventions", "certified", "production", "deployed" or "real store data".
- **Don't call** the naive window "Everseen's method" or name any competitor. Say "the usual approach: detector plus a time window".
- **Don't say** MERL proves the whole chain. It has **no cart, no bag, no scans**: it proves the **pick** step. The bag step is the test rig; the scan match is the rig plus the simulation.
- MERL is **non-commercial research use**. Fine for a hackathon demo; say "research dataset". Its videos are not in the git repo, only on this laptop (`data/merl`, `app/static/media/merl`).
- COCO photos are not store CCTV. Say "labelled photos" and "this calibrates the detector's confidence", not "accuracy in stores".
- **Don't say** the real footage was matched against scans. It has none. It shows the detector and the gate.
- **Don't say** YOLO was trained by us. It is the stock pretrained YOLOv8n. COCO covers only a handful of grocery classes (bottle, cup, banana, apple, orange), so confidence on real shelves is low: one reason the gate closes on most shots. Fine-tuning on retail SKUs is roadmap.
- If asked about the vision model: "Our CV front end is a lightweight prototype. **Our contribution is the decision layer that sits on top of any detector**, including Everseen's own." This is your strongest positioning: Everseen already has world-class vision. You built what decides **what to do** with vision plus scans, safely.

## 6. Judge questions and answers

**Q: Is this real data?**
A: The engine, the tests and the decision logic are real. The 3,000-session benchmark is simulated, with every assumption listed on screen. The point is a fair, controlled comparison: all six systems score the same sessions. The next step is a pilot store; ClockSync logs the real clock-skew distribution from day one.

**Q: Phones sync time automatically. Is clock skew real?**
A: Most phones are fine: in our simulation we assume 72% of phones have essentially no skew. The damage comes from the minority: auto-time turned off, apps that log local time without a timezone, and offline scan queues. When that minority hits a timestamp matcher, it's 100% failure for that shopper. Also, we don't need to know the cause; we measure the offset from the basket itself.

**Q: Why not just use the server receive time?**
A: We tested it. Store Wi-Fi and mobile dead zones delay uploads by seconds to minutes. In our simulation, server-time matching stopped about 40% of honest shoppers. ClockSync uses the phone's own timeline, which keeps the scan order and spacing intact, and only removes the constant offset.

**Q: Can a thief abuse ClockSync by changing their phone clock?**
A: Shifting the clock moves all scans together; it can't create a scan. Every item still needs its own scan line (one-to-one Hungarian matching), and a visually compatible product. Extra items beyond the scan count trigger R24 (basket count deficit). The worst a clock trick achieves is an ABSTAIN on a single-item basket with an unrecognised SKU, and that is logged.

**Q: Why ABSTAIN instead of flagging everything suspicious?**
A: Because a false accusation costs a customer, and possibly a lawsuit. Losing one unpaid item costs its shelf price. We would rather miss a low-quality case than wrongly stop an honest family. On items with clear video we still flag 96% of unscanned items.

**Q: What does REVIEW actually trigger?**
A: A gentle verification: a staff member checks the basket or asks the shopper to rescan. The message text is fixed and non-accusatory, and ends with "This does not establish intent."

**Q: How do you match multiple items with multiple scans?**
A: A cost matrix over time difference, zone, product-class agreement and quantity. The Hungarian algorithm gives the best one-to-one assignment, so one scan can never "pay" for two items. If the best and second-best pairing are too close (ambiguity margin), we abstain (R11).

**Q: How do you detect barcode swaps?**
A: The camera's object class (for example "apple") is compared with the scanned SKU's class (for example banana). A confident contradiction gives REVIEW (R12). It is class-level, not exact product, which is a known limitation: a cheap and an expensive bottle look alike.

**Q: Privacy?**
A: No faces, no person re-identification, no biometrics. We use item boxes, zones and timestamps only.

**Q: Latency and scale?**
A: About 1.5 ms per basket in Python on a laptop CPU. Each session is independent, so it scales horizontally.

**Q: What would deployment need?**
A: A camera-to-store-server time sync (standard NTP), the Scan & Go app's scan stream, and a detector (ours or Everseen's). ClockSync handles the phone clock without any change to the app.

**Q: What is the weakest part of your project?**
A: (Say this honestly; judges respect it.) Our vision front end is a prototype and our benchmark is simulated. The decision layer is solid and tested. The next milestone is real store video with a real scan log.

**Q: What's the novelty versus existing self-checkout AI?**
A: Three things:
1. Three-state decisions with ABSTAIN as a first-class answer.
2. ClockSync: nobody models that the scan clock belongs to the customer.
3. Session-close reconciliation, which asks "was it paid?" instead of "was it scanned within N seconds?". Each decision ships with an auditable evidence packet.

## 7. What a winning team looks like, and how you match it

Winning teams usually have:
1. **A sharp, specific problem**: yours is the honest shopper falsely flagged in Scan & Go.
2. **One insight others missed**: the scan clock belongs to the customer (ClockSync).
3. **A live demo judges can touch**: the Clock-Skew Lab slider.
4. **Honest numbers with error bars**: Wilson CIs, a SIMULATED label, a stated-assumptions panel.
5. **A deployment story that fits the sponsor**: "a safety layer on top of Everseen's vision."
6. **Calm answers to "what's weak?"**

## 8. If you get more time later (roadmap)
1. Run a YOLOv8 or Everseen detector on real store video and log real scan streams (pilot).
2. Measure the real phone clock-skew distribution per store (already logged per session).
3. Product-level (not class-level) evidence: shelf-position priors and package-size cues for expensive look-alikes.
4. Learn the cost weights from pilot data, keeping the 3-state safety rules fixed.
5. Online / streaming mode: revise decisions as late scans arrive (the rule hooks exist).

## 9. Commands

```
python -m pytest tests -q                                   # 54 tests
python -m tracecart.eval.stress --sessions 3000 --seed 7    # regenerate benchmark (~45 s)
python -m uvicorn app.server:app --host 127.0.0.1 --port 8000
.venv-vision\Scripts\python scripts\detect_real.py data\real\kadena_commissary.webm kadena   # redo the YOLO run (~3 min, CPU)
```
Files: `reports/STRESS_BENCHMARK.md`, `reports/clock_skew_sweep.png` (slide-ready chart), `reports/stress_benchmark.json`.
