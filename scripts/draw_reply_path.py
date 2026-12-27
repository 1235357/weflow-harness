"""Draw POST /v1/inbox using the editable shape exporter from draw_self_host.

The synthetic pickup memo comes from deploy/host.py::probe. The cases follow
deploy/inbox.py::Inbox.submit, which compares exact question digests and commits
the claim before calling the responder. Run with python scripts/draw_reply_path.py.
"""
from pathlib import Path
from xml.etree import ElementTree as ET

if __package__:
    from .draw_self_host import BLUE, JADE, OUT, RULE, RUST, SOFT, Diagram, export
else:
    from draw_self_host import BLUE, JADE, OUT, RULE, RUST, SOFT, Diagram, export

TITLE = "What happens on retry?"
DESCRIPTION = (
    "A local POST to /v1/inbox with ID desk-1 and question pickup first reserves "
    "the ID, searches allowed evidence and stores a cited result or abstention. "
    "An identical retry reads the current state. Changing the question with "
    "that ID returns 409. A local receipt does not deliver a chat message."
)
WHITE, SKY, MINT, PEACH = "#ffffff", "#ecf1fe", "#e6f4ee", "#fcf0e8"
# Each row represents an alternative, including the counterfactual with no
# matching public memo. A second branch reads state even if still pending.
BRANCHES = (
    ("New ID", "首次请求", "Mark the ID pending.", "Search public_client.", (
        (JADE, MINT, "200 ready", "有依据", "Save Thursday and its citation."),
        (RUST, PEACH, "200 withheld", "依据不足", "No source. Decline to answer."),
    )),
    ("Known ID", "已有编号", "Does the text match", "the original exactly?", (
        (BLUE, SKY, "Same text", "原问题", "Read the stored state only."),
        (RUST, PEACH, "Changed text", "换了问题", "409 conflict. Use a new ID."),
    )),
)


def branch(d, x, y, width, index, mobile=False):
    title, subtitle, first, second, rows = BRANCHES[index]
    d.rect(x, y, width, 292 if mobile else 138, WHITE, RULE, 12)
    d.label(x + 16, y + 12, 127, title, 22, BLUE)
    d.label(x + width - 91, y + 16, 78, subtitle, 17, SOFT)
    d.label(x + 16, y + (46 if mobile else 56), width - 30, first, 18 if mobile else 19)
    d.label(x + 16, y + (69 if mobile else 83), width - 30, second, 18 if mobile else 19)
    if mobile:
        a, b, w = x + 9, y + 106, width - 18
    else:
        a, b, w = 641, y - 20, 350
        center = y + 69
        d.line(x + width, center, 29, 0, SOFT)
        d.line(a - 30, center - 48, 0, 96, SOFT)
        d.dot(a - 30, center, 3, SOFT, SOFT)
    for i, (ink, fill, heading, translation, sentence) in enumerate(rows):
        top = b + i * (90 if mobile else 96)
        if not mobile:
            d.line(a - 30, top + 41, 24, 0, SOFT, True)
        d.rect(a, top, w, 79 if mobile else 82, fill, fill, 10)
        d.label(a + 11, top + 10, 163, heading, 20, ink)
        d.label(a + w - 84, top + 12, 75, translation, 17, ink)
        d.label(a + 11, top + 42, w - 19, sentence, 18 if mobile else 19)


def desktop():
    d = Diagram(1024, 572)
    d.label(34, 18, 414, TITLE, 32)
    d.label(770, 27, 227, "POST /v1/inbox", 19, JADE)
    d.rect(31, 177, 222, 168, SKY, SKY, 14)
    d.icon(0, 48, 194, BLUE)
    d.label(101, 198, 135, "Request", 21, BLUE)
    d.label(48, 251, 188, "ID · desk-1", 20)
    d.label(48, 288, 188, "Text · pickup", 20)
    d.line(253, 261, 28, 0, SOFT)
    d.line(281, 158, 0, 206, SOFT)
    d.dot(281, 261, 3, SOFT, SOFT)
    for i in range(2):
        d.line(281, 158 + i * 206, 26, 0, SOFT, True)
        branch(d, 314, 89 + i * 206, 268, i)
    d.line(34, 482, 956, 0, RULE)
    d.label(35, 508, 177, "Local receipt", 22, JADE)
    d.label(208, 512, 123, "本地回执", 17, JADE)
    d.label(363, 511, 625, "Sending a chat message requires a separate adapter.", 19, SOFT)
    return d


def mobile():
    d = Diagram(360, 861)
    d.label(16, 12, 331, TITLE, 25)
    d.label(17, 51, 288, "POST /v1/inbox", 17, JADE)
    d.rect(16, 87, 328, 54, SKY, SKY)
    d.label(32, 100, 130, "ID · desk-1", 19, BLUE)
    d.line(156, 97, 0, 33, RULE)
    d.label(175, 100, 154, "Text · pickup", 19, BLUE)
    d.line(18, 141, 0, 369, SOFT)
    for i in range(2):
        y = 170 + i * 311
        d.line(18, y + 29, 18, 0, SOFT, True)
        if i == 0:
            d.dot(18, y + 29, 3, SOFT, SOFT)
        branch(d, 42, y, 307, i, mobile=True)
    d.label(19, 784, 161, "Local receipt", 20, JADE)
    d.label(184, 787, 133, "本地回执", 17, JADE)
    d.label(19, 816, 326, "Chat needs a separate sender.", 18, SOFT)
    return d


def generate(output=OUT):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    for stem, diagram in (("reply-path", desktop()), ("reply-path-mobile", mobile())):
        export(diagram, stem, output)
        # The shared exporter supplies its own descriptive metadata. Replace it
        # with the local inbox semantics so a screen reader gets this diagram.
        path = output / f"{stem}.svg"
        namespace = "http://www.w3.org/2000/svg"
        ET.register_namespace("", namespace)
        svg = ET.parse(path)
        svg.find(f"{{{namespace}}}title").text = TITLE
        svg.find(f"{{{namespace}}}desc").text = DESCRIPTION
        path.write_text(ET.tostring(svg.getroot(), encoding="ascii", xml_declaration=False).decode() + "\n",
                        encoding="utf-8", newline="\n")


if __name__ == "__main__":
    generate()
