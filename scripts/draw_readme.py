"""Render the README pickup example. All elements remain editable in both formats."""
from pathlib import Path
from xml.etree import ElementTree as ET

if __package__:
    from .draw_self_host import BLUE, JADE, INK, OUT, PAPER, SOFT, Diagram, export
else:
    from draw_self_host import BLUE, JADE, INK, OUT, PAPER, SOFT, Diagram, export


def calendar(d, x, y, ink, weekday):
    d.rect(x+4, y+4, 62, 62, ink, ink, 8)
    d.rect(x, y, 62, 62, "#ffffff", ink, 8)
    d.line(x, y+17, 62, 0, ink)
    for i in (15, 46):
        d.dot(x+i, y+9, 3, ink, ink)
        d.line(x+i, y+9, 0, -15, ink)
    d.label(x+(10 if weekday == "THU" else 15 if weekday == "FRI" else 11), y+26, 48, weekday, 20, ink)


def layout(mobile=False, chinese=False):
    d = Diagram(360, 320) if mobile else Diagram(848, 222)
    # A single parcel and one question, followed by the two possible intents.
    x, y = (19, 22) if mobile else (31, 26)
    d.rect(x, y+1, 32, 27, "#ffda93", INK, 3)
    d.line(x, y+9, 32, 0, INK)
    d.rect(x+13, y+1, 6, 13, PAPER, INK, 1)
    d.line(x+5, y+22, 8, 0, INK)
    d.label(x+46, y-3, 261, "哪天取件？" if chinese else "When is pickup?", 24 if mobile else 27, INK)
    if not mobile:
        d.label(365, 29, 450, "仓库把取件日从周四改到了周五。" if chinese else "The depot moved pickup from Thursday to Friday.", 19, SOFT)
    else:
        d.label(19, 62, 326, "仓库把取件日改到了周五。" if chinese else "The depot changed the date.", 18, SOFT)
    for i, (ink, tint, action, label, date) in enumerate((
        (BLUE, "#e7edfc", "Look up  /  desk-1", "Earlier answer", "THU"),
        (JADE, "#dff3eb", "Ask once  /  desk-2", "Latest notice", "FRI"),
    )):
        if chinese:
            label, date = (("当时的答复", "周四"), ("最新的通知", "周五"))[i]
        x, y = (13, 102+106*i) if mobile else (24+408*i, 80)
        w, h = (334, 96) if mobile else (392, 116)
        d.rect(x, y, w, h, tint, tint, 13)
        calendar(d, x+17 if mobile else x+25, y+(16 if mobile else 26), ink, date)
        left = x+(102 if mobile else 116)
        d.label(left, y+(15 if mobile else 20), 210, action, 17, ink)
        d.label(left, y+(42 if mobile else 49), 225 if mobile else 264, label, 24 if mobile else 28, INK)
    return d


def generate(output=OUT):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    ns = "http://www.w3.org/2000/svg"
    ET.register_namespace("", ns)
    for chinese, mobile in ((False, True), (False, False), (True, True), (True, False)):
        name = "pickup" + ("-zh" if chinese else "") + ("-mobile" if mobile else "")
        export(layout(mobile, chinese), name, output)
        path = output / (name + ".svg")
        svg = ET.parse(path)
        svg.find(f"{{{ns}}}title").text = "One question, two pickup dates"
        svg.find(f"{{{ns}}}desc").text = (
            "The depot moved pickup to Friday. Looking up desk-1 still returns Thursday. "
            "A new search under desk-2 finds Friday."
        )
        if chinese:
            svg.find(f"{{{ns}}}title").text = "哪天取件？"
            svg.find(f"{{{ns}}}desc").text = "查 desk-1 得到周四。换新编号 desk-2 检索更新后的通知，得到周五。"
            for label in svg.iter(f"{{{ns}}}text"):
                label.set("font-family", "Arial, PingFang SC, Microsoft YaHei, sans-serif")
        path.write_text(ET.tostring(svg.getroot(), encoding="ascii", xml_declaration=False).decode() + "\n",
                        encoding="utf-8", newline="\n")


if __name__ == "__main__":
    generate()
