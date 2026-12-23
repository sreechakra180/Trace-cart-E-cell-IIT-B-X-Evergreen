// Builds deck/TraceCart_Finals.pptx. Then run: python deck/animate.py
// Shapes whose objectName starts with "a<number>_" get an entrance animation, in that order.
const pptxgen = require("pptxgenjs");
const path = require("path");
const M = (f) => path.join(__dirname, "media", f);
const B64 = (f) => "data:image/png;base64," + require("fs").readFileSync(M(f)).toString("base64");

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5 in
pres.title = "TraceCart: Scan and Go reconciliation";
pres.theme = { headFontFace: "Calibri", bodyFontFace: "Calibri" };

const INK = "0F1C2B", NIGHT = "0A1520", SIGNAL = "1F57E0", OK = "0B7A53", BAD = "C4271F", WAIT = "9A5C00",
  CONCRETE = "E8ECEF", MUTED = "5B6B7C", PALE = "9FB2C6", WHITE = "FFFFFF", AMBER = "E0A23A", GREY = "9AA5B1";

const W = 13.333;
const T = (s, text, o) => s.addText(text, Object.assign({ isTextBox: true, margin: 0, fontFace: "Calibri", valign: "top" }, o));
const title = (s, text, dark) => T(s, text, { x: 0.6, y: 0.45, w: 12.1, h: 0.95, fontSize: 36, bold: true, color: dark ? WHITE : INK, valign: "middle" });
const caption = (s, text, dark, y = 6.85) => T(s, text, { x: 0.6, y, w: 12.1, h: 0.35, fontSize: 11, color: dark ? PALE : MUTED });
const box = (s, o) => s.addShape(pres.shapes.RECTANGLE, Object.assign({ line: { type: "none" } }, o));
const pill = (s, text, o) => s.addText(text, Object.assign({ shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.08, isTextBox: true, margin: 5,
  fontFace: "Calibri", bold: true, fontSize: 14, color: WHITE, align: "center", valign: "middle" }, o));

// ---------- 1. Title ----------
{
  const s = pres.addSlide(); s.background = { color: NIGHT };
  s.addImage({ path: M("merl_cover.png"), x: 6.9, y: 0, w: 6.433, h: 4.755, objectName: "a1_photo" });
  box(s, { x: 6.9, y: 4.755, w: 6.433, h: 2.745, fill: { color: NIGHT } });
  T(s, "TraceCart", { x: 0.6, y: 1.35, w: 6.0, h: 1.2, fontSize: 60, bold: true, color: WHITE, objectName: "a2_name" });
  T(s, "Every item, from shelf to bag to scan.\nNo honest shopper stopped by a glitch.", { x: 0.6, y: 2.65, w: 6.1, h: 1.3, fontSize: 24, color: "CADCF0", objectName: "a3_tag" });
  T(s, "Mobile Scan & Go loss prevention that reconciles what the camera saw with what the phone scanned, item by item.",
    { x: 0.6, y: 4.25, w: 5.9, h: 0.9, fontSize: 16, color: PALE, objectName: "a4_line" });
  T(s, "E-Cell IIT Bombay × Everseen, National Finals, 10 December 2026", { x: 0.6, y: 6.6, w: 6, h: 0.4, fontSize: 13, color: PALE });
  T(s, "Real store camera (MERL Shopping Dataset): TraceCart marks the gap the item left and follows it in the hand", { x: 6.9, y: 4.9, w: 6.0, h: 0.6, fontSize: 12, color: PALE });
  s.addNotes("Open with the promise: every item from shelf to bag to scan, and never stop an honest shopper because of a technical glitch. The picture is a real store camera; TraceCart drew the red box where the item was taken and follows it in the hand.");
}

// ---------- 2. Problem ----------
{
  const s = pres.addSlide(); s.background = { color: WHITE };
  title(s, "Scan & Go loses money in the gap between two lists");
  const col = (x, head, sub, rows, color, n) => {
    box(s, { x, y: 1.75, w: 4.2, h: 4.4, fill: { color: CONCRETE }, objectName: `a${n}_col` });
    T(s, head, { x: x + 0.3, y: 1.95, w: 3.6, h: 0.5, fontSize: 22, bold: true, color: INK, objectName: `a${n}_h` });
    T(s, sub, { x: x + 0.3, y: 2.45, w: 3.6, h: 0.4, fontSize: 14, color: MUTED, objectName: `a${n}_s` });
    rows.forEach((r, i) => pill(s, r[0], { x: x + 0.3, y: 3.05 + i * 0.72, w: 3.6, h: 0.52, fill: { color: r[1] || color }, align: "left", fontSize: 16, objectName: `a${n}_r${i}` }));
  };
  col(0.6, "What the camera saw", "Items going into the bag (store clock)", [["Milk 1 L, 00:08"], ["Bread, 00:38"], ["Shampoo, 01:08"]], SIGNAL, 1);
  col(5.0, "What the phone sent", "Barcodes scanned (phone clock)", [["Milk 1 L, 00:23"], ["Bread, 00:53"], ["Shampoo: no scan", BAD]], WAIT, 2);
  T(s, "The store has to decide, item by item:", { x: 9.6, y: 1.8, w: 3.2, h: 0.6, fontSize: 18, bold: true, color: INK, objectName: "a3_q" });
  pill(s, "MATCHED: paid", { x: 9.6, y: 2.6, w: 3.1, h: 0.6, fill: { color: OK }, align: "left", objectName: "a4_m" });
  pill(s, "REVIEW: gentle check", { x: 9.6, y: 3.35, w: 3.1, h: 0.6, fill: { color: BAD }, align: "left", objectName: "a5_r" });
  pill(s, "ABSTAIN: video too poor", { x: 9.6, y: 4.1, w: 3.1, h: 0.6, fill: { color: WAIT }, align: "left", objectName: "a6_a" });
  T(s, "Get it wrong one way and theft walks out. Get it wrong the other way and a paying customer is stopped at the door.",
    { x: 9.6, y: 4.95, w: 3.2, h: 1.3, fontSize: 14, color: MUTED, objectName: "a7_t" });
  caption(s, "Example basket. The scan times look 15 s late: is that theft, or just the phone's clock?");
  s.addNotes("Two records of every visit: the camera, on the store clock, and the phone's scan list, on the customer's phone clock. Loss lives in the gap. TraceCart answers per item: matched, review, or abstain. Point at the 15 second difference: that is the setup for the next slide.");
}

// ---------- timeline helper for slides 3 and 4 ----------
const X0 = 1.3, X1 = 8.3, TMAX = 90;
const tx = (t) => X0 + (X1 - X0) * t / TMAX;
function timeline(s) {
  T(s, "Camera\n(store clock)", { x: 0.3, y: 2.25, w: 0.95, h: 0.7, fontSize: 12, bold: true, color: INK });
  T(s, "Phone\n(its own clock)", { x: 0.3, y: 3.75, w: 0.95, h: 0.7, fontSize: 12, bold: true, color: INK });
  box(s, { x: X0, y: 2.58, w: X1 - X0, h: 0.03, fill: { color: GREY } });
  box(s, { x: X0, y: 4.08, w: X1 - X0, h: 0.03, fill: { color: GREY } });
  [0, 15, 30, 45, 60, 75, 90].forEach((t) => T(s, `${t} s`, { x: tx(t) - 0.3, y: 4.95, w: 0.6, h: 0.3, fontSize: 11, color: MUTED, align: "center" }));
  [8, 38, 68].forEach((t, i) => s.addShape(pres.shapes.OVAL, { x: tx(t) - 0.17, y: 2.42, w: 0.34, h: 0.34, fill: { color: SIGNAL }, line: { color: WHITE, width: 1.5 }, objectName: `a1_pick${i}` }));
  ["Milk", "Bread", "Shampoo"].forEach((n, i) => T(s, n, { x: tx([8, 38, 68][i]) - 0.6, y: 1.98, w: 1.2, h: 0.35, fontSize: 13, bold: true, color: SIGNAL, align: "center", objectName: `a1_pl${i}` }));
}

// ---------- 3. Without TraceCart ----------
{
  const s = pres.addSlide(); s.background = { color: WHITE };
  title(s, "Without TraceCart: a clock error looks like theft");
  timeline(s);
  [8, 38, 68].forEach((t, i) => box(s, { x: tx(t - 10), y: 3.75, w: tx(20) - tx(0), h: 0.66, fill: { color: "F6D6D3" }, objectName: `a2_win${i}` }));
  T(s, "Each pick looks for a scan within 10 s", { x: tx(0) + 0.05, y: 4.45, w: 3, h: 0.3, fontSize: 11, color: BAD, objectName: "a2_wl" });
  [23, 53, 83].forEach((t, i) => s.addShape(pres.shapes.OVAL, { x: tx(t) - 0.17, y: 3.92, w: 0.34, h: 0.34, fill: { color: AMBER }, line: { color: WHITE, width: 1.5 }, objectName: `a3_scan${i}` }));
  [8, 38, 68].forEach((t, i) => pill(s, "no scan in window", { x: tx(t) - 0.85, y: 3.05, w: 1.7, h: 0.36, fill: { color: BAD }, fontSize: 11, objectName: `a4_flag${i}` }));
  box(s, { x: 9.0, y: 1.75, w: 3.75, h: 4.4, fill: { color: "FBEDEC" }, objectName: "a5_panel" });
  T(s, "29.0%", { x: 9.3, y: 1.95, w: 3.3, h: 1.1, fontSize: 60, bold: true, color: BAD, objectName: "a5_big" });
  T(s, "of honest shoppers sent to review by the usual approach: a detector plus a 10 s scan window",
    { x: 9.3, y: 3.1, w: 3.2, h: 1.2, fontSize: 15, color: INK, objectName: "a5_lbl" });
  pill(s, "Honest shopper stopped", { x: 9.3, y: 4.5, w: 3.2, h: 0.6, fill: { color: BAD }, fontSize: 16, objectName: "a6_verdict" });
  T(s, "It looks like theft. It is a clock error.", { x: 9.3, y: 5.3, w: 3.3, h: 0.6, fontSize: 14, bold: true, color: BAD, objectName: "a6_line" });
  caption(s, "Phone clocks drift, apps log local time without a timezone (5 h 30 min in India), dead zones delay uploads. 29.0% is from our simulated benchmark: 3,000 visits.");
  s.addNotes("The camera records picks at 8, 38 and 68 seconds. The phone says 23, 53 and 83: it is simply 15 seconds off. Every simple matcher asks: was there a scan within 10 seconds of the pick? No, three times. So an honest shopper is stopped. In our simulated benchmark the usual approach sends 29 percent of honest shoppers to review. We found this flaw in our own first version.");
}

// ---------- 4. With TraceCart ----------
{
  const s = pres.addSlide(); s.background = { color: WHITE };
  title(s, "With TraceCart: ClockSync fixes the clock");
  timeline(s);
  [23, 53, 83].forEach((t, i) => s.addShape(pres.shapes.OVAL, { x: tx(t) - 0.17, y: 3.92, w: 0.34, h: 0.34, fill: { color: "F3DDB0" }, line: { color: WHITE, width: 1.5 }, objectName: `a2_old${i}` }));
  pill(s, "ClockSync: one shift of −15 s explains all 3 items", { x: tx(20), y: 4.55, w: 4.6, h: 0.36, fill: { color: SIGNAL }, fontSize: 12, objectName: "a3_shift" });
  [8, 38, 68].forEach((t, i) => s.addShape(pres.shapes.OVAL, { x: tx(t) - 0.17, y: 3.92, w: 0.34, h: 0.34, fill: { color: OK }, line: { color: WHITE, width: 1.5 }, objectName: `a4_new${i}` }));
  [8, 38, 68].forEach((t, i) => s.addShape(pres.shapes.LINE, { x: tx(t), y: 2.76, w: 0, h: 1.16, line: { color: OK, width: 2, dashType: "dash" }, objectName: `a5_link${i}` }));
  [8, 38, 68].forEach((t, i) => pill(s, "MATCHED", { x: tx(t) - 0.6, y: 3.05, w: 1.2, h: 0.36, fill: { color: OK }, fontSize: 11, objectName: `a5_ok${i}` }));
  box(s, { x: 9.0, y: 1.75, w: 3.75, h: 4.4, fill: { color: "E4F2EC" }, objectName: "a6_panel" });
  T(s, "0.7%", { x: 9.3, y: 1.95, w: 3.3, h: 1.1, fontSize: 60, bold: true, color: OK, objectName: "a6_big" });
  T(s, "of honest shoppers sent to review by TraceCart, on the same 3,000 visits",
    { x: 9.3, y: 3.1, w: 3.2, h: 1.0, fontSize: 15, color: INK, objectName: "a6_lbl" });
  T(s, "Clocks can be wrong. The rhythm of a basket cannot: every item–scan pair votes for a shift, and the shift most items agree on wins.",
    { x: 9.3, y: 4.2, w: 3.25, h: 1.6, fontSize: 14, color: MUTED, objectName: "a7_how" });
  caption(s, "Safety: corrected only when at least 2 items agree and only visually compatible pairs vote. The shift is written into every evidence packet. About 1.5 ms per basket on a laptop CPU.");
  s.addNotes("Same basket. ClockSync lets every plausible item-scan pair vote for a time shift. Minus 15 seconds explains all three items, so we correct and everything matches. Honest shoppers sent to review: 29 percent becomes 0.7 percent. Safety rules: at least two items must agree, only compatible products vote, and the offset is logged in every packet so an auditor can check it.");
}

// ---------- Architecture ----------
{
  const s = pres.addSlide(); s.background = { color: WHITE };
  title(s, "Architecture: camera to decision in one store box");
  const card = (x, y, w, h, head, body, color, name, fill = CONCRETE) => {
    box(s, { x, y, w, h, fill: { color: fill }, objectName: name + "_bg" });
    T(s, head, { x: x + 0.15, y: y + 0.1, w: w - 0.3, h: 0.4, fontSize: 15, bold: true, color, objectName: name + "_h" });
    if (body) T(s, body, { x: x + 0.15, y: y + 0.48, w: w - 0.3, h: h - 0.55, fontSize: 12, color: INK, objectName: name + "_b" });
  };
  const arrow = (x, y, w, h, name) => s.addShape(pres.shapes.LINE, { x, y, w, h, line: { color: MUTED, width: 2, endArrowType: "triangle" }, objectName: name });
  // column labels
  [["Inputs", 0.6], ["Edge box in the store (CPU)", 3.2], ["Reconciliation engine", 7.75], ["Output", 10.75]].forEach(([t, x], i) =>
    T(s, t, { x, y: 1.5, w: i === 1 ? 4.1 : 2.0, h: 0.35, fontSize: 13, bold: true, color: MUTED, objectName: `a${i + 1}_col` }));
  card(0.6, 1.95, 2.2, 1.6, "Ceiling cameras", "The store's existing CCTV, looking down at shelves and the bag zone", SIGNAL, "a1_cam");
  card(0.6, 4.35, 2.2, 1.6, "Scan & Go app", "Scan log: barcode + time on the shopper's phone clock", WAIT, "a1_phone");
  const steps = [["1  Frames", "Sample about 15 fps"], ["2  Detect + track", "YOLOv8n + ByteTrack for items and people; OpenCV MOG2 motion in the shelf zone"],
    ["3  Events", "Pick: item leaves the shelf. Bag: same track enters the bag zone"], ["4  Evidence gate", "People in view, track length, confidence, continuity, light, sharpness"]];
  steps.forEach(([h, b], i) => card(3.2, 1.95 + i * 1.02, 4.1, 0.92, h, b, INK, `a2_s${i}`, "DCE6F7"));
  card(7.75, 1.95, 2.6, 1.15, "ClockSync", "Votes on each phone's clock offset", SIGNAL, "a3_cs");
  card(7.75, 3.2, 2.6, 1.3, "Matcher", "Hungarian assignment, product check, 'leave unmatched' option", SIGNAL, "a3_m");
  card(7.75, 4.6, 2.6, 1.35, "Session close", "Late scans count as paid (R14); short basket gives a gentle check (R24)", SIGNAL, "a3_sc");
  pill(s, "MATCHED", { x: 10.75, y: 1.95, w: 2.0, h: 0.5, fill: { color: OK }, objectName: "a4_m" });
  pill(s, "REVIEW", { x: 10.75, y: 2.55, w: 2.0, h: 0.5, fill: { color: BAD }, objectName: "a4_r" });
  pill(s, "ABSTAIN", { x: 10.75, y: 3.15, w: 2.0, h: 0.5, fill: { color: WAIT }, objectName: "a4_a" });
  card(10.75, 3.85, 2.0, 2.1, "Evidence packet", "Clip, rule ID, clock offset, scores. To the staff tablet or a dashboard", OK, "a4_ep");
  arrow(2.8, 2.75, 0.4, 0, "a1_ar1");
  arrow(7.3, 3.4, 0.45, 0, "a2_ar2");
  arrow(2.8, 5.15, 4.95, 0, "a1_ar3");
  arrow(10.35, 3.4, 0.4, 0, "a3_ar4");
  caption(s, "Measured on a laptop CPU: decision engine about 1.5 ms per basket; shelf-motion pipeline about 11 ms per frame. No GPU needed for the decision side.");
  s.addNotes("Left to right. Inputs: the store's existing ceiling cameras, and the Scan and Go scan log. The edge box samples frames, detects and tracks items with YOLOv8n and ByteTrack, watches motion inside the shelf zone with OpenCV, and turns tracks into two events: pick and bag. Every event passes the evidence gate. The reconciliation engine corrects the phone clock with ClockSync, matches items to scans with a Hungarian assignment that is allowed to leave an item unmatched, and reconciles at session close. Output: matched, review or abstain, with an evidence packet.");
}

// ---------- 5. How it works (rig video) ----------
{
  const s = pres.addSlide(); s.background = { color: NIGHT };
  title(s, "How it works: follow the item, then check the scan", true);
  s.addMedia({ type: "video", path: M("rig_chain.mp4"), cover: B64("rig_cover.png"), x: 0.6, y: 1.6, w: 7.6, h: 4.275, objectName: "rig_video" });
  const steps = [["1", "Pick", "The item leaves the shelf zone", SIGNAL], ["2", "Bag", "The same track enters the bag zone", SIGNAL],
    ["3", "Scan", "Phone scans, clock corrected by ClockSync", WAIT], ["4", "Decide", "MATCHED, REVIEW or ABSTAIN, with the rule", OK]];
  steps.forEach(([n, h, d, c], i) => {
    const y = 1.6 + i * 1.08;
    s.addShape(pres.shapes.OVAL, { x: 8.65, y, w: 0.6, h: 0.6, fill: { color: c }, objectName: `a${i + 1}_dot` });
    T(s, n, { x: 8.65, y, w: 0.6, h: 0.6, fontSize: 20, bold: true, color: WHITE, align: "center", valign: "middle", objectName: `a${i + 1}_n` });
    T(s, h, { x: 9.45, y: y - 0.05, w: 3.3, h: 0.4, fontSize: 20, bold: true, color: WHITE, objectName: `a${i + 1}_h` });
    T(s, d, { x: 9.45, y: y + 0.35, w: 3.3, h: 0.6, fontSize: 14, color: PALE, objectName: `a${i + 1}_d` });
  });
  caption(s, "Click the video to play. Test rig (rendered scene), processed live by our OpenCV pipeline. Same clip twice: scanned gives MATCHED, not scanned gives REVIEW (rule R20).", true);
  s.addNotes("This is the whole chain on our test rig: the bottle is picked from the shelf zone, the same track goes into the bag zone, then we look at the phone's scan list. If it was scanned: matched, no alert. If not: review, with the clip and the rule that fired. The rig scene is rendered; say so.");
}

// ---------- 6. Real store camera ----------
{
  const s = pres.addSlide(); s.background = { color: NIGHT };
  title(s, "On a real store camera, TraceCart finds 84 of 100 picks", true);
  s.addMedia({ type: "video", path: M("merl_item.mp4"), cover: B64("merl_reach.png"), x: 0.6, y: 1.6, w: 6.6, h: 4.878, objectName: "merl_video" });
  const k = [["84 of 100", "labelled picks found on 8 test videos it never saw"], ["77%", "of TraceCart's picks match a human label"], ["0.9 s", "median gap between our pick time and the human's"]];
  k.forEach(([v, l], i) => {
    T(s, v, { x: 7.7, y: 1.65 + i * 1.35, w: 5, h: 0.75, fontSize: 40, bold: true, color: WHITE, objectName: `a${i + 1}_v` });
    T(s, l, { x: 7.7, y: 2.37 + i * 1.35, w: 5, h: 0.5, fontSize: 15, color: PALE, objectName: `a${i + 1}_l` });
  });
  T(s, "Red box: the gap the item left on the shelf, found by comparing the shelf before and after. Yellow: the item in the hand, followed out of the shelf.",
    { x: 7.7, y: 5.75, w: 5.0, h: 0.8, fontSize: 13, color: "CADCF0", objectName: "a4_explain" });
  caption(s, "MERL Shopping Dataset (Mitsubishi Electric Research Labs, non-commercial research use). Tuned on training videos, scored on test videos 27 to 34. It shows the pick; the dataset has no bag or scans.", true);
  s.addNotes("This is not our rig: it is a real store shelf camera from MERL, with every reach labelled by people. Our OpenCV pipeline, no deep model, found 84 of 100 labelled picks on test videos it was never tuned on, and the pick time is within 0.9 seconds of the human label at the median. That timing is exactly what ClockSync and matching need. Be clear: this dataset proves the pick step, it has no bags or scans.");
}

// ---------- 7. Evidence gate ----------
{
  const s = pres.addSlide(); s.background = { color: WHITE };
  title(s, "No alert unless the video can defend it");
  s.addImage({ path: M("degrade_example.jpg"), x: 0.6, y: 1.75, w: 6.4, h: 4.013, objectName: "a1_img" });
  T(s, "Detections the gate accepts are right", { x: 7.5, y: 1.65, w: 5.2, h: 0.4, fontSize: 16, color: MUTED, objectName: "a2_l1" });
  T(s, "76.1%", { x: 7.5, y: 2.0, w: 5.2, h: 0.9, fontSize: 48, bold: true, color: OK, objectName: "a2_v1" });
  T(s, "Detections just below the line (0.25 to 0.45) are right", { x: 7.5, y: 3.05, w: 5.2, h: 0.4, fontSize: 16, color: MUTED, objectName: "a3_l2" });
  T(s, "41.9%", { x: 7.5, y: 3.4, w: 5.2, h: 0.9, fontSize: 48, bold: true, color: BAD, objectName: "a3_v2" });
  T(s, "Darkened, over-exposed or blurred past our thresholds, the detector finds 8 to 19% of items instead of 25%. A missing item would look unscanned, so TraceCart says ABSTAIN instead of accusing.",
    { x: 7.5, y: 4.5, w: 5.2, h: 1.5, fontSize: 15, color: INK, objectName: "a4_t" });
  caption(s, "1,500 hand-labelled COCO photos with grocery and bag objects, 6,403 human boxes, YOLOv8n. Labelled photos, not store CCTV: this calibrates the gate's thresholds.");
  s.addNotes("Our gate checks people in view, track length, detector confidence, continuity, light and sharpness. We tested the thresholds on hand-labelled photos: above our confidence line, detections are right 76 percent of the time, just below it only 42. And when we darken or blur photos past our light and sharpness limits, the detector misses most items, which would look like unscanned items. So below the line TraceCart abstains instead of accusing.");
}

// ---------- Deployment (concept renders) ----------
{
  const s = pres.addSlide(); s.background = { color: NIGHT };
  title(s, "Deployment: software on hardware the store already has", true);
  const shots = [["concept_overhead.jpg", "Ceiling camera view: shelf zone, the gap the item left, the item in hand"],
    ["concept_shopper.jpg", "Shopper scans on their phone; the camera follows the item into the bag"],
    ["concept_edgebox.jpg", "One fanless edge box next to the store's network switch"]];
  shots.forEach(([f, c], i) => {
    const x = 0.6 + i * 4.1;
    s.addImage({ path: M(f), x, y: 1.65, w: 3.9, h: 2.194, objectName: `a${i + 1}_img` });
    T(s, c, { x, y: 3.95, w: 3.9, h: 0.7, fontSize: 14, color: "CADCF0", objectName: `a${i + 1}_c` });
  });
  const bom = [["Cameras", "Existing ceiling CCTV (RTSP), one view per aisle end and one over the bag zone"],
    ["Edge box", "One fanless mini-PC per store; GPU optional, only if detection runs at many fps"],
    ["Integration", "Reads the Scan & Go scan log; sends packets to the staff tablet or a dashboard"]];
  bom.forEach(([h, d], i) => {
    T(s, h, { x: 0.6 + i * 4.1, y: 4.85, w: 3.9, h: 0.4, fontSize: 18, bold: true, color: WHITE, objectName: `a4_h${i}` });
    T(s, d, { x: 0.6 + i * 4.1, y: 5.3, w: 3.8, h: 1.0, fontSize: 14, color: PALE, objectName: `a4_d${i}` });
  });
  caption(s, "AI-generated concept renders of a deployment, not photos of installed hardware. The working build is the software shown on the other slides.", true);
  s.addNotes("This is how it would be deployed. These are concept renders, not photos: say so. The point is that TraceCart is software. It uses the store's existing ceiling cameras, one fanless edge box per store, and the Scan and Go scan log that the store already has. No smart carts, no shelf sensors.");
}

// ---------- 8. Features ----------
{
  const s = pres.addSlide(); s.background = { color: CONCRETE };
  title(s, "What TraceCart adds on top of any detector");
  const f = [["ClockSync", "Finds each phone's clock shift from the basket's rhythm. No calibration, no hardware.", SIGNAL],
    ["Pays-at-checkout check", "A late scan at the end of the aisle still counts as paid (rules R14, R24).", SIGNAL],
    ["No forced matches", "Every item may stay unmatched, so honest items are not pushed onto a neighbour's scan. Fake swap flags dropped 4×.", SIGNAL],
    ["Evidence gate", "Six checks on the video. Poor video means ABSTAIN, never an accusation.", WAIT],
    ["Evidence packet", "Clip, rule ID, clock shift and scores for every decision. Auditable.", OK],
    ["Runs on a laptop CPU", "About 1.5 ms per basket for the decision engine. Uses the store's existing cameras.", OK]];
  f.forEach(([h, d, c], i) => {
    const x = 0.6 + (i % 3) * 4.1, y = 1.7 + Math.floor(i / 3) * 2.45;
    box(s, { x, y, w: 3.85, h: 2.2, fill: { color: WHITE }, shadow: { type: "outer", blur: 6, offset: 2, angle: 90, color: "000000", opacity: 0.12 }, objectName: `a${i + 1}_card` });
    s.addShape(pres.shapes.OVAL, { x: x + 0.3, y: y + 0.3, w: 0.42, h: 0.42, fill: { color: c }, objectName: `a${i + 1}_dot` });
    T(s, h, { x: x + 0.9, y: y + 0.28, w: 2.8, h: 0.5, fontSize: 19, bold: true, color: INK, valign: "middle", objectName: `a${i + 1}_h` });
    T(s, d, { x: x + 0.3, y: y + 0.95, w: 3.3, h: 1.15, fontSize: 14, color: MUTED, objectName: `a${i + 1}_d` });
  });
  caption(s, "Blue: matching. Amber: video quality. Green: trust and deployment.");
  s.addNotes("Six things TraceCart adds. ClockSync. Session-close reconciliation, so a late scan still counts as paid. No forced matches in the assignment, which cut fake barcode-swap flags four times. The evidence gate. An evidence packet for every decision. And it runs on a laptop CPU in about 1.5 milliseconds per basket.");
}

// ---------- 9. Results chart ----------
{
  const s = pres.addSlide(); s.background = { color: WHITE };
  title(s, "Fewer honest shoppers stopped, more theft caught");
  const labels = ["Honest shoppers stopped", "Dishonest baskets caught", "Barcode swaps caught", "Unscanned items flagged"];
  s.addChart(pres.charts.BAR, [
    { name: "Usual approach (detector + 10 s window)", labels, values: [29.0, 66.0, 12.4, 93.0] },
    { name: "TraceCart", labels, values: [0.7, 84.7, 70.2, 86.0] }],
  { x: 0.6, y: 1.55, w: 8.4, h: 5.1, barDir: "col", barGrouping: "clustered", barGapWidthPct: 60, chartColors: [GREY, SIGNAL],
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0\"%\"", dataLabelFontSize: 13, dataLabelFontFace: "+mn-lt", dataLabelColor: INK,
    showLegend: true, legendPos: "t", legendFontSize: 13, legendFontFace: "+mn-lt", legendColor: INK,
    catAxisLabelFontSize: 13, catAxisLabelFontFace: "+mn-lt", catAxisLabelColor: INK, valAxisHidden: true, valAxisMaxVal: 100, valAxisMinVal: 0,
    valGridLine: { style: "none" }, catGridLine: { style: "none" }, objectName: "a1_chart" });
  T(s, "41×", { x: 9.5, y: 1.7, w: 3.2, h: 0.9, fontSize: 48, bold: true, color: OK, objectName: "a2_x" });
  T(s, "fewer honest shoppers stopped (29.0% to 0.7%)", { x: 9.5, y: 2.55, w: 3.2, h: 0.7, fontSize: 15, color: INK, objectName: "a2_l" });
  T(s, "+18.7 pts", { x: 9.5, y: 3.4, w: 3.2, h: 0.9, fontSize: 40, bold: true, color: SIGNAL, objectName: "a3_x" });
  T(s, "more dishonest baskets caught (66.0% to 84.7%)", { x: 9.5, y: 4.2, w: 3.2, h: 0.7, fontSize: 15, color: INK, objectName: "a3_l" });
  T(s, "The window flags 7 points more unscanned items because it flags almost everything, including 29% of honest shoppers.",
    { x: 9.5, y: 5.1, w: 3.2, h: 1.4, fontSize: 13, color: MUTED, objectName: "a4_t" });
  caption(s, "Simulated benchmark, seed 7, 11,492 items. Repeated over 10 more seeds (30,000 visits): TraceCart 0.5 to 0.9% honest shoppers stopped in every run, the window 26.5 to 29.2%.");
  s.addNotes("Scored on exactly the same simulated visits. Honest shoppers stopped: 29 percent to 0.7, about 41 times fewer. Dishonest baskets caught: up from 66 to 85 percent. Barcode swaps: 12 to 70 percent. Be upfront about the trade-off: the window flags slightly more unscanned items, because it flags nearly everything. We ran 10 more seeds; the worst TraceCart run beats the best window run.");
}

// ---------- 10. Skew sweep ----------
{
  const s = pres.addSlide(); s.background = { color: WHITE };
  title(s, "Whatever the clock error, TraceCart stays near zero");
  const labels = ["0 s", "2 s", "5 s", "10 s", "15 s", "20 s", "30 s", "1 min", "2 min", "10 min", "1 h", "5.5 h"];
  s.addChart(pres.charts.LINE, [
    { name: "Timestamp window 10 s", labels, values: [10.0, 9.5, 21.5, 85.5, 99.0, 100, 100, 100, 100, 100, 100, 100] },
    { name: "TraceCart", labels, values: [1.0, 1.0, 1.5, 0.5, 2.0, 2.5, 1.5, 0.5, 1.0, 0.5, 1.5, 2.0] }],
  { x: 0.6, y: 1.55, w: 8.6, h: 5.1, chartColors: [BAD, OK], lineSize: 3, lineDataSymbol: "circle", lineDataSymbolSize: 7,
    showLegend: true, legendPos: "t", legendFontSize: 13, legendFontFace: "+mn-lt", legendColor: INK,
    catAxisLabelFontSize: 12, catAxisLabelFontFace: "+mn-lt", catAxisLabelColor: INK, valAxisLabelFontSize: 12, valAxisLabelFontFace: "+mn-lt", valAxisLabelColor: MUTED,
    valAxisMaxVal: 100, valAxisMinVal: 0, valAxisLabelFormatCode: "0\"%\"", showValAxisTitle: true, valAxisTitle: "Honest shoppers stopped", valAxisTitleFontSize: 12, valAxisTitleColor: MUTED,
    showCatAxisTitle: true, catAxisTitle: "How far the phone clock is off", catAxisTitleFontSize: 12, catAxisTitleColor: MUTED,
    valGridLine: { color: "E3E8ED", size: 0.5 }, catGridLine: { style: "none" }, objectName: "a1_chart" });
  T(s, "15 s", { x: 9.7, y: 1.7, w: 3, h: 0.9, fontSize: 48, bold: true, color: BAD, objectName: "a2_x" });
  T(s, "off is enough for a timestamp window to stop almost every honest shopper (99%).", { x: 9.7, y: 2.55, w: 3, h: 1.0, fontSize: 15, color: INK, objectName: "a2_l" });
  T(s, "0.5–2.5%", { x: 9.7, y: 3.75, w: 3.2, h: 0.9, fontSize: 40, bold: true, color: OK, objectName: "a3_x" });
  T(s, "for TraceCart at every skew we tried, up to the 5 h 30 min timezone bug.", { x: 9.7, y: 4.6, w: 3, h: 1.0, fontSize: 15, color: INK, objectName: "a3_l" });
  caption(s, "Simulated, 200 visits per point, every phone shifted by the same amount. In a pilot, every evidence packet records the measured shift, so the real distribution comes for free.");
  s.addNotes("Here we force every phone to be off by a fixed amount. A 10 second window collapses at 10 to 15 seconds. TraceCart stays between half a percent and 2.5 percent all the way to the 5 and a half hour timezone bug. Caveat: the skew mix is an assumption, which is why a pilot measures it in week one.");
}

// ---------- 11. What is real ----------
{
  const s = pres.addSlide(); s.background = { color: WHITE };
  title(s, "What is real, what is rendered, what is simulated");
  const rows = [
    [{ text: "Evidence", options: { bold: true, color: WHITE, fill: { color: INK } } }, { text: "Data", options: { bold: true, color: WHITE, fill: { color: INK } } }, { text: "Status", options: { bold: true, color: WHITE, fill: { color: INK } } }],
    ["Pick detection, 84 of 100", "MERL store camera, human labels, 8 test videos", { text: "Real", options: { bold: true, color: OK } }],
    ["Gate thresholds, 76% vs 42%", "1,500 hand-labelled COCO photos", { text: "Real", options: { bold: true, color: OK } }],
    ["Gate on store footage, 2 of 212 shots pass", "8 public-domain supermarket videos, 15,075 boxes", { text: "Real", options: { bold: true, color: OK } }],
    ["Shelf → bag → scan chain", "Test rig processed live by our OpenCV pipeline", { text: "Rendered scene", options: { bold: true, color: WAIT } }],
    ["29.0% vs 0.7%, skew sweep", "3,000 visits + 10 seeds × 3,000", { text: "Simulated", options: { bold: true, color: SIGNAL } }],
    ["Engine speed, about 1.5 ms per basket", "Measured on this laptop's CPU", { text: "Real", options: { bold: true, color: OK } }]];
  s.addTable(rows, { x: 0.6, y: 1.65, w: 12.1, colW: [4.3, 5.6, 2.2], fontSize: 15, fontFace: "Calibri", color: INK, rowH: 0.62,
    border: { type: "solid", pt: 0.75, color: "D5DCE3" }, valign: "middle", margin: [4, 10, 4, 10], objectName: "a1_table" });
  caption(s, "Everything on this slide can be opened live in our console. We say which is which before you ask.");
  s.addNotes("Judges trust teams that separate what is real from what is simulated. Read the status column. The point: the vision steps are tested on real, human-labelled data; the decision logic is tested on a large simulated benchmark; the rig shows the full chain end to end.");
}

// ---------- 12. Close ----------
{
  const s = pres.addSlide(); s.background = { color: NIGHT };
  T(s, "Why TraceCart for Everseen", { x: 0.6, y: 0.6, w: 12, h: 0.9, fontSize: 36, bold: true, color: WHITE });
  const pts = [["Trust", "41× fewer honest shoppers stopped in our benchmark. A false accusation costs a customer for life."],
    ["Catches more", "85% of dishonest baskets and 70% of barcode swaps, against 66% and 12% for a timestamp window."],
    ["Drop-in", "Software only, on the store's existing cameras and the Scan & Go scan log. About 1.5 ms per basket."]];
  pts.forEach(([h, d], i) => {
    const x = 0.6 + i * 4.1;
    T(s, h, { x, y: 1.9, w: 3.8, h: 0.6, fontSize: 26, bold: true, color: ["3FD29A", "7EA6FF", "F2C46D"][i], objectName: `a${i + 1}_h` });
    T(s, d, { x, y: 2.55, w: 3.7, h: 1.4, fontSize: 16, color: "CADCF0", objectName: `a${i + 1}_d` });
  });
  box(s, { x: 0.6, y: 4.5, w: 12.1, h: 1.8, fill: { color: "13253A" }, objectName: "a4_ask" });
  T(s, "Our ask: a 4-week pilot in one Scan & Go store", { x: 0.9, y: 4.7, w: 11.5, h: 0.6, fontSize: 24, bold: true, color: WHITE, objectName: "a4_t" });
  T(s, "Week 1 measures every phone's real clock shift from the evidence packets, at no cost. Weeks 2 to 4 run TraceCart in shadow mode next to the current system and compare decisions.",
    { x: 0.9, y: 5.3, w: 11.5, h: 0.9, fontSize: 16, color: PALE, objectName: "a4_d" });
  T(s, "TraceCart: catch the loss, never the honest shopper.", { x: 0.6, y: 6.6, w: 12, h: 0.5, fontSize: 18, bold: true, color: WHITE, objectName: "a5_end" });
  s.addNotes("Close on three words: trust, catches more, drop-in. Then the ask: a four-week pilot. Week one measures real phone clock shifts for free, because every packet records the offset. Then shadow mode next to the current system. End line: catch the loss, never the honest shopper.");
}

pres.writeFile({ fileName: path.join(__dirname, "TraceCart_Finals.pptx") }).then((f) => console.log("wrote", f));
