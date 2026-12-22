#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""同行广告反推 v2.0.2 的独立回归检查。仅对已信任且已解压的本地源码运行。
用法  python3 广告拆解回归测试.py /path/to/competitor-ad-teardown
也可从 Skill 根目录运行，不传路径。仅依赖 Python 标准库。
会导入指定目录的 scripts/normalize_ads.py。测试不安装软件，不查询广告库。
日期固定为 2026-12-22。若重构了函数接口或报表格式，请同步调整适配层。
退出码 0 表示全部满足本清单，1 表示有不符项，2 表示无法加载。
"""
import argparse
import importlib.util
import json
import sys
import tempfile
from datetime import date
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True


class CheckDate(date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 22)


def ad(key, **kw):
    data = dict(id=str(key), publisher="A", media_type="video",
                body=f"sample-{key}", is_active=True, start_date="2026-12-20")
    data.update(kw)
    return data


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder", type=Path, nargs="?", default=Path.cwd(),
                    help="已解压且可信的 Skill 根目录，内含 scripts")
    path = ap.parse_args().folder.resolve() / "scripts" / "normalize_ads.py"
    if not path.is_file():
        print("找不到 normalize_ads.py，请指定含 scripts 的目录。", file=sys.stderr)
        return 2
    try:
        spec = importlib.util.spec_from_file_location("ad_review_target", path)
        n = importlib.util.module_from_spec(spec)
        sys.path.insert(0, str(path.parent))
        sys.modules[spec.name] = n
        spec.loader.exec_module(n)
    except Exception as exc:
        print("加载失败", repr(exc), file=sys.stderr)
        return 2

    checks = []

    def check(code, name):
        def add(func):
            checks.append((code, name, func))
            return func
        return add

    def report(*rows):
        ads = n.normalize(list(rows))
        return n.report_skeleton(ads, n.dedupe(ads), "basket", "CO")

    def groups(*rows):
        return n.dedupe(n.normalize(list(rows)))

    def first_line(text, keyword):
        return next((row for row in text.splitlines() if keyword in row), "未找到指标")

    @check("C1", "普通在投广告的日期差为 2 天")
    def current():
        days = n.normalize([ad(1)])[0]["days_running"]
        return days == 2, days

    @check("C2", "结束早于开始时不编造时长")
    def broken_date():
        days = n.normalize([ad(1, end_date="2026-01-01")])[0]["days_running"]
        return days is None, days

    @check("C3", "同文案的目录广告与视频分开")
    def kind():
        count = len(groups(ad(1, body="same", media_type="catalog_ad"), ad(2, body="same")))
        return count == 2, count

    @check("C4", "空结果没有伪造的头部占比")
    def empty():
        s = report()
        return "样本为空" in s and "头部发布者占比" not in s, s[:120]

    @check("R1", "已停投且无结束日，不累计到观察日")
    def stopped():
        rows = n.normalize([ad(1, is_active=False, start_date="2026-01-01")])
        days = rows[0].get("days_running") if rows else None
        return days is None, f"days_running={days}"

    @check("R2", "未来计划结束日不计入已观察时长")
    def future_end():
        days = n.normalize([ad(1, end_date="2027-06-30")])[0].get("days_running")
        return days == 2, f"days_running={days}"

    @check("R3", "同一广告 ID 重复命中 3 次只计 1 个变体")
    def repeat():
        row = groups(ad(51), ad(51), ad(51))[0]
        ids = row.get("variant_ids", [])
        return row.get("variant_count") == 1 and len(ids) == 1, (row.get("variant_count"), ids)

    @check("R4", "在投榜单不展示目录广告")
    def top():
        s = report(ad(1, publisher="CAT_ONLY", media_type="catalog_ad", start_date="2026-01-01"), ad(2))
        if "投放最久的广告" not in s:
            raise ValueError("请更新榜单标题适配")
        section = s.split("投放最久的广告", 1)[1].split("\n## ", 1)[0]
        return "CAT_ONLY" not in section and "| A " in section, first_line(section, "CAT_ONLY")

    @check("R5", "同文案的在投记录不能被更早的停投记录遮盖")
    def live_rep():
        rows = groups(ad(1, body="same", is_active=False, start_date="2026-01-01",
                         end_date="2026-01-03"), ad(2, body="same"))
        seen = [(r.get("id"), r.get("is_active")) for r in rows]
        return any(active is True for _, active in seen), seen

    @check("R6", "导出后能找回同文案下两条视频和两种行动按钮")
    def media():
        rows = groups(ad(1, body="same", videos=["first.mp4"], cta="Shop"),
                      ad(2, body="same", videos=["second.mp4"], cta="WhatsApp"))
        out = json.dumps(rows, ensure_ascii=False)
        missing = [v for v in ("first.mp4", "second.mp4", "Shop", "WhatsApp") if v not in out]
        return not missing, f"缺少 {missing}"

    @check("R7", "正文和标题数组保留所有版本")
    def body_list():
        rows = groups(ad(1, body=None, ad_creative_bodies=["TXT_A", "TXT_B"],
                         ad_creative_link_titles=["TTL_A", "TTL_B"]))
        out = json.dumps(rows, ensure_ascii=False)
        missing = [v for v in ("TXT_A", "TXT_B", "TTL_A", "TTL_B") if v not in out]
        return not missing, f"缺少 {missing}"

    @check("R8", "归一化结果保留页面、来源、国家及语言线索")
    def source():
        fields = dict(page_id="PAGE_556", platform="TEST_SOURCE", country="CO",
                      languages=["es"], source_url="https://ads.example/111")
        out = json.dumps(groups(ad(111, **fields)), ensure_ascii=False)
        missing = [v for v in ("PAGE_556", "TEST_SOURCE", '"CO"', '"es"', "https://ads.example/111")
                   if v not in out]
        return not missing, f"缺少 {missing}"

    @check("R9", "1 天和 2 天的中位数保留 1.5 天")
    def median():
        s = report(ad(1, start_date="2026-12-21"), ad(2))
        line = first_line(s, "中位数")
        return "1.5" in line, line

    @check("R10", "上游明确报错并带空数组时拒绝作为有效零结果")
    def backend_error():
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "response.json"
            path.write_text(json.dumps({"error": {"message": "Quota exceeded"}, "data": []}),
                            encoding="utf-8")
            try:
                result = n.load_ads(str(path))
            except (ValueError, RuntimeError):
                return True, "已拒绝"
            return False, f"返回 {result!r}"

    @check("R11", "异常字段不阻断同批正常广告")
    def numeric():
        rows = n.normalize([ad(1, body=123), ad(2)])
        return any(str(r.get("id")) == "2" for r in rows), "正常记录没有保留"

    @check("R12", "原始输入中的空对象不算一条有效广告")
    def empty_object():
        rows = n.normalize([{}, ad(1)])
        return len(rows) == 1 and str(rows[0].get("id")) == "1", f"计入 {len(rows)} 条"

    passed = 0
    with patch.object(n, "date", CheckDate, create=True):
        for code, name, run in checks:
            try:
                ok, evidence = run()
            except Exception as exc:
                ok, evidence = False, f"{type(exc).__name__} {exc}"
            passed += int(ok)
            print(("PASS" if ok else "CHECK"), code, name, "" if ok else str(evidence))
    print(f"共 {len(checks)} 项，通过 {passed} 项，需核对 {len(checks)-passed} 项。")
    return int(passed != len(checks))


if __name__ == "__main__":
    sys.exit(main())
