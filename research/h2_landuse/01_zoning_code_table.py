"""Write zoning_code_table.csv: every zoning code and its category, from zone names only.

Usage: python 01_zoning_code_table.py <main.zip> <detail.zip>

Written before any station buffer was computed. It reads no station and no trip data.
Categories: C commercial, E educational, I industrial (amendment A2), R residential,
O other, X plan-extent outline (not a zone: excluded from the join).
"""

import sys
from pathlib import Path

import pandas as pd
import pyogrio

LAYERS = {"main": (sys.argv[1], "主計圖-面"), "detail": (sys.argv[2], "細計-面")}
EXTENTS = {"規劃範圍", "細部計畫範圍"}

# Names that a keyword rule would misread, or that mix uses: decided one by one.
EXCEPTIONS = {
    "住商混合區": ("O", "mixes residential and commercial"),
    "特定休閒旅館住宅專用區": ("O", "mixes hotel and residential"),
    "駐華使領館辦公暨住宅專用區": ("O", "mixes office and residential"),
    "產業生活特定專用區(一)(住)": ("O", "mixes industry and residential"),
    "溫泉產業特定專用區": ("O", "hot-spring leisure, not industry"),
    "工商混合區": ("I", "industrial + commercial: both are in the work/school group"),
    "幼稚園及托兒所用地": ("O", "childcare, not a school zone"),
    "圖書館及托兒所用地": ("O", "library and childcare"),
    "中央各軍事學校同學會館建築用地": ("O", "alumni hall, not a school"),
    # Amendment A19. 臺北市敦化南北路特定專用區土地及建築物使用管制要點, point 9: anything the
    # control points do not set follows the rules for 第三種商業區. Source: Taipei City legal
    # interpretation FE213597, https://laws.gov.taipei/law/Interpretation/Content/FE213597
    **{name: ("C", "A19: control points, point 9, default to 第三種商業區 rules (FE213597)")
       for name in ("敦化南北路特定專用區(A區)", "敦化南北路特定專用區(B區)", "敦化南北路特定專用區(A區)(遷)")},
}
SCHOOL_WORDS = ("國小用地", "國中用地", "高中用地", "高職用地", "大專用地", "師專用地", "工專用地",
                "海專用地", "學校", "大學", "醫學院", "文教區", "文教用地")  # fmt: skip
COMMERCIAL_WORDS = ("商業", "商務", "工商服務", "業務", "辦公服務", "金融")
INDUSTRIAL_WORDS = ("工業", "產業")
# Government land: "other" in the primary labels, work/school in one sensitivity analysis (A8).
GOVERNMENT_WORDS = ("機關", "行政")


def categorise(code: str, name: str) -> tuple[str, str]:
    if code in EXTENTS or name in EXTENTS:
        return "X", "plan-extent outline"
    if name in EXCEPTIONS:
        return EXCEPTIONS[name]
    for words, category in ((SCHOOL_WORDS, "E"), (INDUSTRIAL_WORDS, "I"), (COMMERCIAL_WORDS, "C")):
        for word in words:
            if word in name:
                return category, f"name contains {word}"
    if "住宅" in name:
        return "R", "name contains 住宅"
    return "O", "default"


def main() -> None:
    frames = []
    for layer, (path, shape) in LAYERS.items():
        zones = pyogrio.read_dataframe(f"/vsizip/{path}/{shape}.shp", encoding="cp950")
        frames.append(pd.DataFrame({
            "layer": layer,
            "code": zones["分區簡稱"].fillna("").str.strip(),
            "name": zones["使用分區"].fillna("").str.strip(),
            "hectares": zones.geometry.area.abs() / 1e4,
        }))  # fmt: skip
    table = (
        pd.concat(frames).groupby(["code", "name", "layer"])["hectares"].sum().unstack(fill_value=0)
        .rename(columns={"main": "main_ha", "detail": "detail_ha"}).reset_index()
    )  # fmt: skip
    decided = [categorise(c, n) for c, n in zip(table["code"], table["name"], strict=True)]
    table["category"] = [d[0] for d in decided]
    table["reason"] = [d[1] for d in decided]
    table["government_land"] = [
        "yes" if k == "O" and any(w in n for w in GOVERNMENT_WORDS) else "" for k, n in zip(table["category"], table["name"], strict=True)
    ]
    table = table.sort_values(["category", "detail_ha"], ascending=[True, False]).round(2)
    table.to_csv(Path(__file__).with_name("zoning_code_table.csv"), index=False, encoding="utf-8-sig")
    print(table.groupby("category")[["main_ha", "detail_ha"]].agg(["sum", "size"]).round(0).to_string())
    for category in "CEIR":
        part = table[table["category"] == category]
        print(category, "; ".join(f"{n}" for n in part["name"]))
    print("O, largest:", "; ".join(table[table["category"] == "O"]["name"].head(45)))


if __name__ == "__main__":
    main()
