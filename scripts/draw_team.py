"""Regenerate the bilingual Grass / Forge example and its editable sources."""
from pathlib import Path
from xml.etree import ElementTree as ET

if __package__:
    from .draw_self_host import BLUE, INK, JADE, OUT, RUST, SOFT, Diagram, export
else:
    from draw_self_host import BLUE, INK, JADE, OUT, RUST, SOFT, Diagram, export

SVG = "http://www.w3.org/2000/svg"
WHITE = "#ffffff"
MINT = "#dff3eb"
ICE = "#e7edfc"
PEACH = "#fcebdc"


def chat(d, x, y):
    """Two overlapping speech bubbles."""
    d.rect(x, y, 32, 23, WHITE, JADE, 7)
    d.line(x+6, y+23, -2, 6, JADE)
    d.line(x+4, y+29, 9, -6, JADE)
    for offset in (8, 15, 22):
        d.dot(x+offset, y+9, 1, JADE, JADE)
    d.rect(x+14, y+15, 28, 20, JADE, JADE, 7)
    d.line(x+37, y+35, 2, 5, JADE)
    d.line(x+39, y+40, -7, -5, JADE)
    for offset in (23, 32):
        d.dot(x+offset, y+25, 1, WHITE, WHITE)


def route(d, x, y):
    """A shared stem branches to two destinations."""
    d.line(x+20, y+33, 0, -17, BLUE)
    d.line(x+20, y+17, -14, -9, BLUE)
    d.line(x+20, y+17, 14, -9, BLUE)
    d.dot(x+6, y+7, 6, WHITE, BLUE)
    d.dot(x+34, y+7, 6, WHITE, BLUE)
    d.dot(x+20, y+33, 7, BLUE, BLUE)
    d.line(x+17, y+33, 2, 2, WHITE)
    d.line(x+19, y+35, 4, -5, WHITE)


def checklist(d, x, y):
    d.rect(x+8, y+5, 31, 35, RUST, RUST, 5)
    d.rect(x+4, y+2, 31, 35, WHITE, RUST, 5)
    d.rect(x+13, y-1, 13, 7, PEACH, RUST, 3)
    for row in (14, 25):
        d.line(x+10, y+row, 2, 2, RUST)
        d.line(x+12, y+row+2, 4, -5, RUST)
        d.line(x+21, y+row, 8, 0, RUST)


def conversation(d, x, y, w, mobile, chinese):
    # Use the request and reply from examples/team_workflow.py.
    if chinese:
        messages = (("找一下最近", "核验过的剪辑版。"), ("示例剪辑 v2。", "审核单 sample-02。"))
        widths = (262, 195) if mobile else (166, 177)
    else:
        reply = ("Demo cut v2.", "Reference: sample-02.") if mobile else (
            "Demo cut v2.", "Reference:", "sample-02.")
        messages = (("Find the last", "verified cut."), reply)
        widths = (234, 233) if mobile else (142, 142)
    for i, (lines, width) in enumerate(zip(messages, widths)):
        if mobile and not i:
            lines = (("" if chinese else " ").join(lines),)
        left = x + (14 if not i else w-width-14)
        top = y + (56+44*i if mobile else 62+66*i)
        fill, ink = (WHITE, INK) if not i else (JADE, WHITE)
        if not mobile and chinese and i:
            top += 10
        d.rect(left, top, width, 39+22*(len(lines)-1), fill, fill, 12)
        for row, label in enumerate(lines):
            d.label(left+10, top+7+row*22, width-16, label, 18, ink)


def roles(d, mobile, chinese):
    grass = (("核对群聊和项目权限。", "转交获准的任务。", "复核后向原群回复。", "核对发送回执。") if chinese else
             ("Checks group access.", "Routes approved work.", "Replies after review.", "Checks send receipts."))
    forge = (("分派核查任务。", "跟踪进度。", "汇总核查结果，", "交回团队复核。") if chinese else
             ("Assigns a worker.", "Tracks progress.", "Returns the result", "for review."))
    positions = ((16, 82, 328, 169), (16, 309, 328, 188), (16, 555, 328, 188)) if mobile else (
        (24, 76, 205, 218), (350, 76, 236, 218), (707, 76, 209, 218))
    specs = (("微信群" if chinese else "WeChat", JADE, MINT, chat, ()),
             ("Grass", BLUE, ICE, route, grass),
             ("Forge", RUST, PEACH, checklist, forge))
    for (name, ink, fill, icon, lines), (x, y, w, h) in zip(specs, positions):
        d.rect(x, y, w, h, fill, fill, 17)
        icon(d, x+18, y+13)
        d.label(x+75, y+15, w-83, name, 25, ink)
        if not lines:
            conversation(d, x, y, w, mobile, chinese)
            continue
        for i, line in enumerate(lines):
            top = 62+24*i+12*(i//2) if mobile else 73+24*i+24*(i//2)
            d.label(x+17, y+top, w-28, line, 18)
        d.line(x+18, y+(116 if mobile else 133), w-36, 0,
               "#bdcce6" if name == "Grass" else "#e7c6af")


def exchanges(d, mobile, chinese):
    # Each pair carries a request in one direction and a separate result back.
    names = (("请求", "回复"), ("任务", "结果")) if chinese else (
        ("Request", "Reply"), ("Task", "Results"))
    for i, (outbound, inbound) in enumerate(names):
        if mobile:
            y = (251, 497)[i]
            d.line(42, y+6, 0, 46, BLUE, True)
            d.label(56, y+17, 96, outbound, 17, BLUE)
            d.line(206, y+52, 0, -46, JADE, True)
            d.label(220, y+17, 96, inbound, 17, JADE)
        else:
            x = (229, 586)[i]
            d.line(x+7, 176, 107, 0, BLUE, True)
            d.line(x+114, 248, -107, 0, JADE, True)
            for y, name, ink in ((145, outbound, BLUE), (217, inbound, JADE)):
                offset = 43 if chinese else {"Request": 27, "Reply": 37, "Task": 41, "Results": 30}[name]
                d.label(x+offset, y, 115-offset, name, 17, ink)


def cuts(d, mobile, chinese):
    """Both approvals match their cuts. The newest file has no review."""
    d.label(19 if mobile else 28, 756 if mobile else 335, 190,
            "视频审核记录" if chinese else "Video reviews", 20)
    for i, version in enumerate(("v1", "v2", "v3")):
        x = 35+113*i if mobile else 201+251*i
        y = 798 if mobile else 324
        ink = (SOFT, JADE, RUST)[i]
        fill = JADE if i == 1 else WHITE
        face = WHITE if i == 1 else ink
        d.rect(x, y, 64, 43, fill, ink, 5)
        for column in (x+6, x+58):
            for row in (y+8, y+21, y+34):
                d.dot(column, row, 1, face, face)
        d.label(x+19, y+7, 34, version, 22, face)
        if i == 1:
            d.dot(x+63, y+1, 11, WHITE, JADE)
            d.line(x+58, y+1, 4, 4, JADE)
            d.line(x+62, y+5, 7, -9, JADE)
        label = ("sample-01", "sample-02", "暂无记录" if chinese else "No review")[i]
        status = "审核通过" if chinese else "Approved"
        if mobile:
            d.label(x-11, y+50, 101, label, 17, ink)
            if i != 2:
                d.label(x-9, y+73, 101, status, 17, ink)
        else:
            d.label(x+84, y+(9 if i == 2 else -3), 143, label, 19, ink)
            if i != 2:
                d.label(x+84, y+21, 143, status, 17, ink)


def layout(mobile=False, chinese=False):
    d = Diagram(360, 1072) if mobile else Diagram(940, 506)
    title = "为什么回复里写的是 v2？" if chinese else "Why does the reply say v2?"
    d.label(18 if mobile else 26, 12 if mobile else 18, 323 if mobile else 600,
            title, 22 if mobile else 29)
    d.label(19 if mobile else (843 if chinese else 766), 46 if mobile else 29, 75 if chinese else 154,
            "虚构示例" if chinese else "Fictional example", 17, SOFT)
    roles(d, mobile, chinese)
    exchanges(d, mobile, chinese)
    cuts(d, mobile, chinese)
    follow_up = "请补上审核日期。" if chinese else "Include the review date."
    if mobile:
        d.label(20, 905, 320, "回执确认这条回复已发出。" if chinese else "The receipt shows that Grass sent", 18, SOFT)
        d.label(20, 932, 320, "谁读过这条回复仍不清楚。" if chinese else "the reply. It can’t tell us who read it.", 18, SOFT)
        d.rect(16, 972, 328, 82, MINT, MINT, 12)
        d.label(32, 983, 298, follow_up, 20, JADE)
        d.label(32, 1015, 298, "关联原任务，等待批准。" if chinese else "Linked follow-up awaits approval.", 18)
    else:
        d.label(28, 391, 885, "回执确认这条回复已发出。谁读过这条回复仍不清楚。" if chinese else
                "The receipt shows that Grass sent the reply. It can’t tell us who read it.", 19, SOFT)
        d.rect(24, 431, 892, 54, MINT, MINT, 12)
        d.label(40, 444, 180 if chinese else 250, follow_up, 20, JADE)
        d.label(316 if not chinese else 241, 445, 584,
                "Grass 把追加请求关联到原任务，等待批准。" if chinese else
                "Grass links this follow-up to the original task and waits for approval.", 18)
    return d


def generate(output=OUT):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    ET.register_namespace("", SVG)
    for chinese in (False, True):
        for mobile in (False, True):
            stem = "team" + ("-zh" if chinese else "") + ("-mobile" if mobile else "")
            export(layout(mobile, chinese), stem, output)
            path = output / f"{stem}.svg"
            root = ET.parse(path).getroot()
            root.set("lang", "zh-CN" if chinese else "en")
            root.find(f"{{{SVG}}}title").text = (
                "Grass 和 Forge 如何从微信群里找回已审核的视频版本" if chinese else
                "How Grass and Forge find a reviewed video cut from a WeChat request")
            root.find(f"{{{SVG}}}desc").text = (
                "虚构示例。Grass 核对群聊和项目权限，把获准的任务交给 Forge。"
                "Forge 分派核查任务并返回结果。v3 暂无审核记录，v2 是审核记录与版本相符且已通过的最新版本。"
                "复核后，Grass 向群里回复 v2。发送回执无法证明谁已读。补充审核日期的请求仍待批准。" if chinese else
                "In this fictional example, Grass checks group access and routes an approved task to Forge. "
                "Forge assigns a worker. Cut v3 lacks a review, so v2 is the newest cut with a matching approval. "
                "After review, Grass replies with v2. "
                "The send receipt cannot tell us who read the reply. A request for the review date awaits approval.")
            for label in root.iter(f"{{{SVG}}}text"):
                label.set("font-family", "Arial, PingFang SC, Microsoft YaHei, sans-serif")
            # The shared SVG writer draws the open arrowhead for positive deltas.
            # Draw.io and Excalidraw already orient it along the signed edge.
            for line in root.iter(f"{{{SVG}}}path"):
                command = line.get("d")
                shaft, arrow, _ = command.partition("m")
                if arrow and "-" in shaft:
                    line.set("d", shaft + ("m-5 7l5 -7 5 7" if mobile else "m7 -5l-7 5 7 5"))
            path.write_text(ET.tostring(root, encoding="ascii", xml_declaration=False).decode() + "\n",
                            encoding="utf-8", newline="\n")


if __name__ == "__main__":
    generate()
