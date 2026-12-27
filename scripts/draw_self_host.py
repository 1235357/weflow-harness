"""Generate native, editable WeFlow diagrams with the Python standard library.

The diagram describes the local search service on a Linux ECS instance.
Optional integrations remain outside the default request path.
"""
import json
from pathlib import Path
import xml.etree.ElementTree as ET

OUT = Path(__file__).resolve().parents[1] / "docs" / "figures"
PAPER, INK, SOFT, RULE = "#faf9f5", "#192c3c", "#435867", "#cad5d6"
BLUE, JADE, RUST = "#214caa", "#106553", "#984525"
CARDS = (
    (BLUE, "#ecf1fe", "Ask locally", "127.0.0.1:8790",
     ("Use the CLI or send a local", "HTTP request with the", "server’s token.")),
    (JADE, "#e6f4ee", "Enforce scope", "project=team  ·  role=client",
     ("The server sets the project", "and role. A request cannot", "override either setting.")),
    (BLUE, "#ecf1fe", "Find sources", "SQLite FTS5",
     ("Search public_client only.", "Keep the source reference", "for each matching excerpt.")),
)
RESULTS = (
    (JADE, "Evidence found", "Return excerpts with citations."),
    (RUST, "Too little evidence", "Abstain from answering."),
)


class Diagram:
    """All coordinates are in SVG pixels. Each shape stays individually editable."""

    def __init__(self, width, height):
        self.w, self.h, self.shapes = width, height, []
        self.rect(2, 2, width - 4, height - 4, PAPER, RULE, 18)

    def rect(self, x, y, w, h, color, stroke, radius=10):
        self.shapes.append(("rectangle", x, y, w, h, stroke, color, radius))

    def dot(self, x, y, r, fill, ink):
        self.shapes.append(("ellipse", x-r, y-r, 2*r, 2*r, ink, fill, 0))

    def line(self, x, y, dx, dy, color, arrow=False):
        self.shapes.append(("arrow" if arrow else "line", x, y, dx, dy, color, "", 0))

    def label(self, x, y, width, text, size=19, color=INK):
        self.shapes.append(("text", x, y, width, round(size*1.25), color, text, size))

    def icon(self, i, x, y, ink):
        if i == 0:
            self.rect(x, y+1, 36, 30, "#ffffff", ink, 4)
            self.line(x+1, y+8, 34, 0, ink)
            self.line(x+7, y+14, 6, 5, ink)
            self.line(x+13, y+19, -6, 5, ink)
            self.line(x+19, y+24, 8, 0, ink)
        elif i == 1:
            self.dot(x+18, y+11, 10, "#ffffff", ink)
            self.rect(x+3, y+11, 30, 22, "#ffffff", ink, 4)
            self.dot(x+18, y+20, 2, ink, ink)
            self.line(x+18, y+21, 0, 5, ink)
        else:
            self.rect(x+4, y, 23, 30, "#ffffff", ink, 4)
            for k in range(2):
                self.line(x+9, y+7+6*k, 12, 0, ink)
            self.dot(x+26, y+22, 8, "#ffffff", ink)
            self.line(x+32, y+28, 6, 6, ink)


def layout(mobile):
    d = Diagram(360, 962) if mobile else Diagram(1024, 526)
    d.label(18 if mobile else 34, 18, 314, "WeFlow Harness", 28 if mobile else 32)
    d.label(19 if mobile else 750, 56 if mobile else 27, 250, "SELF-HOSTED SEARCH", 17, JADE)
    if mobile:
        d.rect(10, 96, 340, 764, "#ffffff", RULE, 14)
        d.label(25, 108, 307, "Linux ECS instance", 23)
        d.label(26, 142, 310, "Non-root user  ·  systemd --user", 18, SOFT)
    else:
        d.rect(25, 81, 974, 351, "#ffffff", RULE, 14)
        d.label(48, 99, 306, "Linux ECS instance", 24)
        d.label(551, 103, 425, "One unprivileged user  ·  systemd --user", 19, SOFT)
    for i, (ink, wash, title, detail, lines) in enumerate(CARDS):
        x, y = (21, 182 + i*179) if mobile else (44 + i*323, 149)
        w = 318 if mobile else 290
        d.rect(x, y, w, 155 if mobile else 177, wash, wash)
        d.icon(i, x+17, y+12 if mobile else y+16, ink)
        d.label(x+69, y+14 if mobile else y+18, w-84, title, 22, ink)
        for j, text in enumerate(lines):
            d.label(x+16, y+(52+23*j if mobile else 60+24*j), w-29, text, 18)
        d.label(x+16, y+(124 if mobile else 140), w-28, detail, 17, ink)
        if i < len(CARDS)-1:
            if mobile:
                d.line(180, y+159, 0, 16, SOFT, True)
            else:
                d.line(x+w+4, y+88, 24, 0, SOFT, True)
    for i, (ink, title, action) in enumerate(RESULTS):
        x, y = (29, 712 + i*68) if mobile else (57 + i*478, 348)
        d.line(x, y+3, 0, 48, ink)
        d.label(x+13, y, 285, title, 20, ink)
        d.label(x+13, y+27, 286 if mobile else 385, action, 18 if mobile else 19)
    if mobile:
        d.label(22, 872, 318, "Optional private model", 20, BLUE)
        d.label(22, 901, 318, "Chat and outbound delivery", 18, SOFT)
        d.label(22, 925, 318, "need separate integrations.", 18, SOFT)
    else:
        d.label(44, 464, 286, "Optional private model", 21, BLUE)
        d.label(396, 465, 590, "Chat and outbound delivery need separate integrations.", 19, SOFT)
    return d


def export(d, stem, output):
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", role="img",
                     width=str(d.w), height=str(d.h), viewBox=f"0 0 {d.w} {d.h}")
    ET.SubElement(svg, "title").text = "A self-hosting example for WeFlow Harness"
    ET.SubElement(svg, "desc").text = (
        "Local questions use a server-defined project and role. SQLite FTS5 searches "
        "public_client records for evidence. The service cites excerpts or abstains."
    )
    drawing = ET.Element("mxfile", host="app.diagrams.net")
    page = ET.SubElement(drawing, "diagram", id=stem, name="WeFlow Harness")
    model = ET.SubElement(page, "mxGraphModel", pageWidth=str(d.w), pageHeight=str(d.h), grid="0")
    root = ET.SubElement(model, "root")
    ET.SubElement(root, "mxCell", id="0")
    ET.SubElement(root, "mxCell", id="1", parent="0")
    elements = []
    for i, (kind, x, y, w, h, ink, val, n) in enumerate(d.shapes, 2):
        uid = f"wf{i}"
        shape = dict(id=uid, type=kind, x=x, y=y, width=abs(w), height=abs(h), angle=0,
                     strokeColor=ink, backgroundColor="transparent", strokeWidth=2,
                     fillStyle="solid", strokeStyle="solid", roughness=0, opacity=100,
                     groupIds=[], frameId=None, roundness=None, seed=5119+i, version=1,
                     versionNonce=16107+i, isDeleted=False, boundElements=None,
                     updated=1, link=None, locked=False)
        cell = ET.SubElement(root, "mxCell", id=uid, parent="1", value=val if kind=="text" else "")
        point = dict(x=str(x), y=str(y), width=str(w), height=str(h))
        if kind == "text":
            bold = n > 19 or n <= 17
            attrib = {"font-size": str(n), "font-family": "Arial, sans-serif",
                      "font-weight": "bold" if bold else "normal"}
            ET.SubElement(svg, "text", x=str(x), y=str(y+n), fill=ink, **attrib).text = val
            style = (f"text;html=0;align=left;verticalAlign=middle;spacing=0;fontSize={n};"
                     f"fontStyle={int(bold)};fontColor={ink};")
            shape.update(text=val, originalText=val, fontSize=n, fontFamily=2,
                         textAlign="left", verticalAlign="top", lineHeight=1.25,
                         autoResize=True, containerId=None, baseline=n)
        elif kind in {"rectangle", "ellipse"}:
            colors = {"stroke": ink, "stroke-width": "1.8", "fill": val}
            head = "ellipse;" if kind == "ellipse" else "rounded=1;arcSize=12;"
            if kind == "ellipse":
                ET.SubElement(svg, "circle", cx=str(x+w//2), cy=str(y+w//2), r=str(w//2), **colors)
            else:
                ET.SubElement(svg, "rect", **point, rx=str(n), **colors)
                shape["roundness"] = {"type": 3}
            style = f"{head}strokeColor={ink};strokeWidth=2;fillColor={val};"
            shape["backgroundColor"] = val
        else:
            path = f"M{x} {y}l{w} {h}"
            arrow = kind == "arrow"
            if arrow:
                path += "m-7 -5l7 5 -7 5" if w else "m-5 -7l5 7 5 -7"
            ET.SubElement(svg, "path", d=path, stroke=ink, fill="none",
                          **{"stroke-width": "2", "stroke-linejoin": "round", "stroke-linecap": "round"})
            style = f"endArrow={'open' if arrow else 'none'};strokeWidth=2;strokeColor={ink};"
            shape.update(points=[[0, 0], [w, h]], startBinding=None, endBinding=None,
                         startArrowhead=None, endArrowhead="arrow" if arrow else None,
                         lastCommittedPoint=None)
            cell.set("edge", "1")
            geo = ET.SubElement(cell, "mxGeometry", relative="1", **{"as": "geometry"})
            for label, a, b in (("sourcePoint", x, y), ("targetPoint", x+w, y+h)):
                ET.SubElement(geo, "mxPoint", x=str(a), y=str(b), **{"as": label})
        if kind not in {"arrow", "line"}:
            cell.set("vertex", "1")
            ET.SubElement(cell, "mxGeometry", **point, **{"as": "geometry"})
        cell.set("style", style)
        elements.append(shape)
    for ext, tree in (("svg", svg), ("drawio", drawing)):
        ET.indent(tree)
        (output / f"{stem}.{ext}").write_text(ET.tostring(tree, encoding="unicode").encode("ascii", "xmlcharrefreplace").decode() + "\n",
                                              encoding="utf8", newline="\n")
    scene = dict(type="excalidraw", version=2, source="https://excalidraw.com",
                 elements=elements, appState={"viewBackgroundColor": PAPER, "gridSize": None}, files={})
    (output / f"{stem}.excalidraw").write_text(json.dumps(scene, indent=2) + "\n",
                                              encoding="utf8", newline="\n")


def generate(output=OUT):
    output.mkdir(parents=True, exist_ok=True)
    for mobile in (False, True):
        export(layout(mobile), "self-host-mobile" if mobile else "self-host", output)


if __name__ == "__main__":
    generate()
