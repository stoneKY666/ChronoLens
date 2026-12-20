"""Offline retrieval diagnostic. Does not call a model or measure historical accuracy."""
import sys
from pathlib import Path
import csv

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import retrieval

# Fixed passage labels are tied to this corpus snapshot. Never use these as generator input.
CASES = [
    ("岳飞", "籍贯和家世", "song365", [1]),
    ("岳飞", "向周同学射箭", "song365", [2]),
    ("岳飞", "宗泽传授阵图", "song365", [4]),
    ("岳飞", "襄阳六郡的战略地位", "song365", [27]),
    ("岳飞", "郾城之战", "song365", [57,58,60]),
    ("岳飞", "班师与十二道金牌", "song365", [64]),
    ("岳飞", "岳飞背上的刺字", "song365", [75]),
    ("岳飞", "韩世忠追问莫须有", "song365", [78]),
    ("岳飞", "岳家军的军纪", "song365", [80]),
    ("辛弃疾", "考中进士后如何入仕", "song401", [3]),
    ("辛弃疾", "擒获张安国", "song401", [4]),
    ("辛弃疾", "在湖南建军", "song401", [8]),
    ("辛弃疾", "江西饥荒时怎么办", "song401", [9]),
    ("明代宦官刘瑾", "八虎的来历", "ming304", [3]),
    ("明代宦官刘瑾", "司礼监与东厂", "ming304", [5]),
    ("明代宦官刘瑾", "为什么被捕", "ming304", [7]),
    ("斯提里科", "出使波斯", "eb1911", [2]),
    ("斯提里科", "与阿拉里克交战", "eb1911", [4]),
    ("Stilicho", "拥立儿子的传闻", "eb1911", [6]),
    ("斯提里科", "他在哪里遇害", "eb1911", [7]),
]
NEG = ["北宋官员林墨川", "刘瑾", "宋代刘瑾", "新造人物沈云汀"]


def main():
    lib = retrieval.Library()
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["人物", "主题", "目标材料", "首条正确材料位置", "前五条候选"])
    for person, topic, doc, ids in CASES:
        expected = [f"R{doc}.{i}" for i in ids]
        hits = list(retrieval.search(lib.select(person), topic, 10))
        rank = next((i for i, key in enumerate(hits, 1) if key in expected), 0)
        writer.writerow([person, topic, "|".join(expected), rank, "|".join(hits[:5])])
    for person in NEG:
        writer.writerow([person, "不应绑定", "none", "", "|".join(d["id"] for d in lib.select(person))])


if __name__ == "__main__":
    main()
