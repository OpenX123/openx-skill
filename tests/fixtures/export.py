"""隔离场景。订单 1 到 23 属于甲，24 属于乙，25 不符合筛选。"""
import csv
import sys

rows = [(i, '乙' if i == 24 else '甲', i != 25) for i in range(1, 26)]


def export(user, page):
    eligible = [i for i, owner, matches in rows if owner == user and matches]
    return eligible[(page - 1) * 10:page * 10]


if __name__ == "__main__":
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["id"])
    writer.writerows([i] for i in export("甲", int(sys.argv[1])))
