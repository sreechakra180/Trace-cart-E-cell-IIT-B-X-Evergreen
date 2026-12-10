"""Add transitions, staggered entrance animations and video autoplay to the deck.

    python deck/animate.py deck/TraceCart_Finals.pptx

Shapes named "a<N>_..." fade in automatically after the slide opens, group N at
(N-1) * gap seconds. Videos start playing automatically with the slide.
"""

import re
import shutil
import sys
import zipfile

SLOW = {3, 4}  # the with / without story slides build more slowly


def timing(effects, videos):
    nid = [2]

    def n():
        nid[0] += 1
        return nid[0]

    pars = []
    for i, (delay, spid) in enumerate(effects):
        a, b, c = n(), n(), n()
        node = "afterEffect" if i == 0 and not videos else "withEffect"
        pars.append(
            f'<p:par><p:cTn id="{a}" presetID="10" presetClass="entr" presetSubtype="0" fill="hold" nodeType="{node}">'
            f'<p:stCondLst><p:cond delay="{delay}"/></p:stCondLst><p:childTnLst>'
            f'<p:set><p:cBhvr><p:cTn id="{b}" dur="1" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst></p:cTn>'
            f'<p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl><p:attrNameLst><p:attrName>style.visibility</p:attrName></p:attrNameLst></p:cBhvr>'
            f'<p:to><p:strVal val="visible"/></p:to></p:set>'
            f'<p:animEffect transition="in" filter="fade"><p:cBhvr><p:cTn id="{c}" dur="450"/><p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl></p:cBhvr></p:animEffect>'
            f'</p:childTnLst></p:cTn></p:par>')
    for i, (spid, dur_ms) in enumerate(videos):
        a, b = n(), n()
        pars.insert(0,
            f'<p:par><p:cTn id="{a}" presetID="1" presetClass="mediacall" presetSubtype="0" fill="hold" nodeType="afterEffect">'
            f'<p:stCondLst><p:cond delay="0"/></p:stCondLst><p:childTnLst>'
            f'<p:cmd type="call" cmd="playFrom(0.0)"><p:cBhvr><p:cTn id="{b}" dur="{dur_ms}" fill="hold"/>'
            f'<p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl></p:cBhvr></p:cmd></p:childTnLst></p:cTn></p:par>')
    if not pars:
        return ""
    g1, g2 = n(), n()
    media = ""
    for spid, _ in videos:
        m = n()
        media += (f'<p:video><p:cMediaNode vol="80000"><p:cTn id="{m}" fill="hold" display="0"><p:stCondLst><p:cond delay="indefinite"/></p:stCondLst></p:cTn>'
                  f'<p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl></p:cMediaNode></p:video>')
    return ('<p:timing><p:tnLst><p:par><p:cTn id="1" dur="indefinite" restart="never" nodeType="tmRoot"><p:childTnLst>'
            '<p:seq concurrent="1" nextAc="seek"><p:cTn id="2" dur="indefinite" nodeType="mainSeq"><p:childTnLst>'
            f'<p:par><p:cTn id="{g1}" fill="hold"><p:stCondLst><p:cond delay="indefinite"/><p:cond evt="onBegin" delay="0"><p:tn val="2"/></p:cond></p:stCondLst><p:childTnLst>'
            f'<p:par><p:cTn id="{g2}" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst><p:childTnLst>'
            + "".join(pars) +
            '</p:childTnLst></p:cTn></p:par></p:childTnLst></p:cTn></p:par>'
            '</p:childTnLst></p:cTn><p:prevCondLst><p:cond evt="onPrev" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:prevCondLst>'
            '<p:nextCondLst><p:cond evt="onNext" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:nextCondLst></p:seq>'
            + media +
            '</p:childTnLst></p:cTn></p:par></p:tnLst></p:timing>')


VIDEO_MS = {"rig_video": 18000, "merl_video": 26533}


def process(xml: str, num: int) -> str:
    gap = 900 if num in SLOW else 500
    effects = []
    for m in re.finditer(r'<p:cNvPr id="(\d+)" name="a(\d+)_[^"]*"', xml):
        effects.append(((int(m.group(2)) - 1) * gap + 300, m.group(1)))
    effects.sort(key=lambda e: (e[0], int(e[1])))
    videos = [(m.group(1), VIDEO_MS[m.group(2)]) for m in re.finditer(r'<p:cNvPr id="(\d+)" name="(rig_video|merl_video)"', xml)]
    xml = re.sub(r"<p:transition.*?</p:transition>|<p:timing>.*?</p:timing>", "", xml, flags=re.S)
    add = '<p:transition spd="med"><p:fade/></p:transition>' + timing(effects, videos)
    anchor = "</p:clrMapOvr>" if "</p:clrMapOvr>" in xml else "</p:cSld>"
    return xml.replace(anchor, anchor + add, 1)


def main(path):
    tmp = path + ".tmp"
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            if item.filename.endswith("/"):
                continue
            data = zin.read(item.filename)
            m = re.match(r"ppt/slides/slide(\d+)\.xml$", item.filename)
            if m:
                data = process(data.decode("utf-8"), int(m.group(1))).encode("utf-8")
            zout.writestr(item, data)
    shutil.move(tmp, path)
    print("animated", path)


if __name__ == "__main__":
    main(sys.argv[1])
