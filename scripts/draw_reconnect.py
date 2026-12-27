"""Render real, synthetic replay decisions for GitHub, draw.io and Excalidraw."""
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.draw_self_host import BLUE, INK, JADE, OUT, RUST, SOFT, Diagram, export
from weflow.orchestration.reconnect_trace import sample_reconnect


SVG = "http://www.w3.org/2000/svg"
ICE, MINT, ASH = "#e7edfc", "#deefe9", "#efeee9"


def label(row, zh):
    key = row["answer"]["reply_to"]
    if row["room"] != "internal":
        return "外部群的请求" if zh else "External request"
    if row["answer"]["room"] != row["room"]:
        return f"别的群回复 {key}" if zh else f"{key} in another room"
    return f"本群回复 {key}" if zh else f"{key} in this room"


def draw(trace, mobile, zh):
    d = Diagram(360, 618) if mobile else Diagram(930, 390)
    title = "重连后，还要处理哪几条？" if zh else "Which messages still need a reply?"
    if mobile and not zh:
        title = "What still needs a reply?"
    d.label(18 if mobile else 25, 12 if mobile else 17, d.w-34, title, 22 if mobile else 28)
    d.label(18 if mobile else 26, 48 if mobile else 63, d.w-32,
            ("M4 追问进度   M5 字幕   M6 日期" if zh else "M4 Status    M5 Titles    M6 Date")
            if mobile else
            ("六条消息相同。M4 追问进度，M5 核实片头字幕，M6 核实审片日期。" if zh else
             "Same six messages. M4 asks for an update, M5 about the titles and M6 about the review date."),
            16 if mobile else 18, SOFT)
    if not mobile:
        for x, heading in zip((28, 273, 682),
                              ("回执指向", "进入同一张工单的消息", "重启后工单数") if zh else
                              ("Reply target", "Messages in the brief", "Cases after restart")):
            d.label(x, 104, 208, heading, 16, BLUE)
    for i, scene in enumerate(trace["scenes"].values()):
        y = 92+i*124 if mobile else 141+i*53
        x = 21 if mobile else 278
        d.label(20 if mobile else 28, y if mobile else y+5, 220, label(scene, zh), 18)
        for j, decision in enumerate(scene["decisions"]):
            xx = x+j*(54 if mobile else 60)
            yy = y+35 if mobile else y
            keep = decision["reason"] == "included"
            ink, fill = (BLUE, ICE) if keep else (SOFT, ASH)
            d.rect(xx, yy, 47 if mobile else 50, 36, fill, ink if keep else fill, 8)
            d.label(xx+10, yy+6, 28, decision["message_id"], 17, ink)
            if keep:
                d.line(xx+11, yy+30, 24, 0, BLUE)
        count = scene["count"]
        unchanged = scene["replayed"] and scene["case_id"] == scene["after_id"]
        if not unchanged:
            raise ValueError("The replay changed the case. Inspect the trace before publication.")
        if mobile:
            digits = [x["message_id"] for x in scene["decisions"] if x["reason"] == "included"]
            group = " + ".join(digits) or ("无" if zh else "No request")
            result = f"{group}  →  {count} 张工单" if zh else f"{group}  →  {count} " + ("case" if count == 1 else "cases")
            d.label(22, y+80, 310, result, 17, JADE if count else RUST)
        else:
            d.line(638, y+18, 28, 0, SOFT, True)
            d.label(687, y+2, 33, str(count), 22, JADE if count else RUST)
            reason = ("原工单" if zh else "Same ID") if count else ("无派单权限" if zh else "No worker access")
            d.label(726, y+5, 177, reason, 17, JADE if count else RUST)
    d.label(20 if mobile else 27, d.h-36, d.w-40,
            ("蓝色下划线表示待处理消息。" if zh else "Underlined messages need review.")
            if mobile else
            ("下划线表示待处理消息。每行用独立样例数据库运行，再用原编号重试。" if zh else
             "Underlined messages need review. Each row uses a fresh database, then replays the same batch."),
            16, SOFT)
    return d


def generate(output=OUT):
    output = Path(output)
    output.mkdir(exist_ok=True, parents=True)
    trace = sample_reconnect()
    ET.register_namespace("", SVG)
    for zh in (False, True):
        for mobile in (False, True):
            name = "reconnect" + ("-zh" if zh else "") + ("-mobile" if mobile else "")
            export(draw(trace, mobile, zh), name, output)
            path = output / f"{name}.svg"
            root = ET.parse(path).getroot()
            root.set("lang", "zh-CN" if zh else "en")
            root.find(f"{{{SVG}}}title").text = "断线恢复的四种结果" if zh else "Four reconnect outcomes"
            root.find(f"{{{SVG}}}desc").text = " | ".join(
                label(row, zh) + " → " + ", ".join(
                    x["message_id"] for x in row["decisions"] if x["reason"] == "included")
                + f" ({row['count']})" for row in trace["scenes"].values())
            path.write_text(ET.tostring(root, encoding="ascii", xml_declaration=False).decode()+"\n",
                            encoding="utf8", newline="\n")


if __name__ == "__main__":
    generate()
