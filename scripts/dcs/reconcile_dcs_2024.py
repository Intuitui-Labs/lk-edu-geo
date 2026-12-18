#!/usr/bin/env python3
"""Reconcile the package's GN list (OCHA COD-AB / Survey Department pcodes) with the
Department of Census and Statistics (DCS) "GN Division list with Local Authority",
as at 19 March 2024 (GNDList_Final.xlsx), and add each GN's local authority (council).

Usage (from the repo root; source files live in ./sources/, which is git-ignored):
  python3 scripts/dcs/reconcile_dcs_2024.py \
      --dcs sources/dcs/GNDList_Final.xlsx \
      --gb sources/geoboundaries/geoBoundaries-LKA-ADM4_simplified.geojson   # optional

Writes:
  data/reconciliation/dcs-2024-ds-crosswalk.csv
  data/reconciliation/dcs-2024-gn-crosswalk.csv
  data/reconciliation/local-authorities.csv
  data/reconciliation/summary.json
  src/data/lk-edu-data.json   (adds fields; never deletes or renames existing ids)

Requires: pandas, openpyxl; geopandas only if --gb is given.
Nothing here fetches from the network.
"""
import argparse, collections, difflib, hashlib, json, re, sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "reconciliation"


def clean(s):
    if s is None or (isinstance(s, float) and pd.isna(s)):
        return ""
    return re.sub(r"\s+", " ", str(s).replace("_x000D_", " ").replace("\n", " ")).strip()


def norm(s):
    return re.sub(r"[^a-z0-9]", "", clean(s).lower())


MUSLIM = {"md", "mp", "muslim"}
TAMIL = {"td", "tamil"}


def tokens(s):
    return set(re.findall(r"[a-z]+", clean(s).lower().replace(".", "")))


def compatible(a, b):
    """Numbered or community-split GNs ("Kalmunaikudi 10" vs "11", "Md" vs "Td") are different GNs."""
    da, db = re.findall(r"\d+", clean(a)), re.findall(r"\d+", clean(b))
    if da and db and [int(x) for x in da] != [int(x) for x in db]:
        return False
    ta, tb = tokens(a), tokens(b)
    if (ta & MUSLIM and tb & TAMIL) or (ta & TAMIL and tb & MUSLIM):
        return False
    return True


def sim(a, b):
    if not compatible(a, b):
        return 0.0
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def load_dcs(path):
    raw = pd.read_excel(path, dtype=str)
    rows = raw[raw["GND_UID"].notna()].copy()
    footer = raw[raw["GND_UID"].isna()]
    rows["dcs_code"] = "LK" + rows["GND_UID"].str.strip()
    rows["dcs_ds"] = rows["dcs_code"].str[:6]
    for c in ["Province_Name", "District_Name", "DSD_Name", "GND_Name", "GND_NUM", "LG_Code", "LG_Name"]:
        rows[c] = rows[c].map(clean)
    assert rows["dcs_code"].is_unique, "duplicate GND_UID in DCS list"
    return rows.reset_index(drop=True), footer


def map_ds(dcs, ds_leg):
    """Map each DCS DS code to a package DS (same district pcode prefix, closest name)."""
    leg_name = dict(zip(ds_leg.p_code, ds_leg.name))
    out = []
    for code, grp in dcs.groupby("dcs_ds"):
        name = grp["DSD_Name"].iloc[0]
        cands = [c for c in ds_leg.p_code if c[:4] == code[:4]]
        best = max(cands, key=lambda c: (sim(name, leg_name[c]), c == code))
        s = sim(name, leg_name[best])
        # A DCS DS whose name is a prefix-extension of a package DS (e.g. "Kalmunai North Sub")
        # and whose closest match is already taken by an exact name is folded into it.
        out.append(dict(dcs_ds_code=code, dcs_ds_name=name, pkg_ds_code=best,
                        pkg_ds_name=leg_name[best], name_similarity=round(s, 2), n_gn_dcs=len(grp)))
    m = pd.DataFrame(out)
    m["relation"] = m.apply(
        lambda r: "same_code" if r.dcs_ds_code == r.pkg_ds_code else "code_renumbered", axis=1)
    many = m.pkg_ds_code.value_counts()
    m.loc[m.pkg_ds_code.isin(many[many > 1].index), "relation"] = "dcs_splits_package_ds"
    return m


def match_gns(dcs, gn, dsmap, gb_names):
    dcs = dcs.copy()
    dcs["pkg_ds"] = dcs["dcs_ds"].map(dict(zip(dsmap.dcs_ds_code, dsmap.pkg_ds_code)))
    gn = gn.copy()
    gn["pkg_ds"] = gn["p_code"].str[:6]
    gn["blank"] = gn["name"].map(lambda x: clean(x) == "")
    pairs = {}  # dcs index -> (gn index, how)
    used_l = set()

    def accept(i, j, how):
        pairs[i] = (j, how)
        used_l.add(j)

    # Pass 1: names within the mapped DS (codes can be renumbered or reshuffled).
    for ds, gl in gn.groupby("pkg_ds"):
        gd = dcs[dcs.pkg_ds == ds]
        cand = []
        for i, rd in gd.iterrows():
            for j, rl in gl.iterrows():
                if rl.blank:
                    continue
                s = sim(rd.GND_Name, rl["name"])
                same_suffix = rd.dcs_code[-3:] == rl.p_code[-3:]
                same = rd.dcs_code == rl.p_code
                if s >= 0.5:
                    cand.append((s + 0.15 * same_suffix + 0.1 * same, s, i, j))
        cand.sort(reverse=True)
        for score, s, i, j in cand:
            if i in pairs or j in used_l:
                continue
            if s >= 0.75 or (s >= 0.5 and score >= 0.65):
                accept(i, j, "name")
    # Pass 2: identical code left over (package name blank, or name changed).
    by_code = {r.p_code: j for j, r in gn.iterrows()}
    for i, rd in dcs.iterrows():
        if i in pairs:
            continue
        j = by_code.get(rd.dcs_code)
        if j is not None and j not in used_l and gn.loc[j, "pkg_ds"] == rd.pkg_ds:
            accept(i, j, "code")
    # Pass 3: package rows with no name, named through the 2019 geoBoundaries polygon at their centre.
    if gb_names is not None:
        for j, rl in gn[gn.blank & ~gn.index.isin(used_l)].iterrows():
            gbn = gb_names.get(rl.p_code, "")
            if not gbn or gbn.lower().startswith("unknown"):
                continue
            pool = dcs[(dcs.pkg_ds == rl.pkg_ds) & ~dcs.index.isin(pairs.keys())]
            best = max(pool.iterrows(), key=lambda t: sim(t[1].GND_Name, gbn), default=None)
            if best is not None and sim(best[1].GND_Name, gbn) >= 0.85:
                accept(best[0], j, "geoboundaries_name")
    return dcs, gn, pairs


def classify(rd, rl, how):
    if how == "geoboundaries_name":
        return "package_name_blank_matched_by_2019_polygon_name"
    if rd.dcs_code == rl.p_code:
        if clean(rl["name"]) == "":
            return "same_code_package_name_blank"
        if norm(rd.GND_Name) == norm(rl["name"]):
            return "same_code_same_name"
        return "same_code_spelling_differs" if sim(rd.GND_Name, rl["name"]) >= 0.6 else "same_code_name_differs"
    if rd.dcs_code[:6] != rl.p_code[:6] and rd.dcs_code[-3:] == rl.p_code[-3:]:
        return "ds_code_renumbered"
    return "gn_code_changed"


def parse_councils(dcs, gn_district):
    """Return council table and per-DCS-row list of council ids."""
    rec = {}
    names = collections.defaultdict(collections.Counter)
    row_ids = []
    for _, r in dcs.iterrows():
        dist = r.dcs_code[:4]  # LK + province digit + district digit
        codes = [c.strip() for c in r.LG_Code.split("/")]
        nms = [clean(n) for n in r.LG_Name.split("/")]
        if len(codes) != len(nms):
            raise ValueError(f"council code/name count differs for {r.dcs_code}: {r.LG_Code} | {r.LG_Name}")
        ids = []
        for c, n in zip(codes, nms):
            lid = f"LA_{dist}_{c}"
            names[lid][n] += 1
            rec.setdefault(lid, dict(id=lid, dcs_district_pcode=dist, dcs_lg_code=c,
                                     district_id=gn_district.get(r.dcs_code)))
            ids.append(lid)
        row_ids.append(ids)
    # One council can reach into a second district (e.g. Vavuniya North PS also covers GNs in
    # Welioya DS, Mullaitivu). Same name in two districts -> one council, id from the district
    # holding most of its GNs.
    count = collections.Counter(x for ids in row_ids for x in ids)
    byname = collections.defaultdict(list)
    for lid in rec:
        byname[norm(names[lid].most_common(1)[0][0])].append(lid)
    alias = {}
    for _, lids in byname.items():
        if len(lids) > 1:
            keep = max(lids, key=lambda x: count[x])
            for x in lids:
                if x != keep:
                    alias[x] = keep
                    names[keep].update(names[x])
                    rec[keep].setdefault("other_district_ids", []).append(rec[x]["district_id"])
                    rec[keep].setdefault("merged_codes", []).append(x)
    for x in alias:
        rec.pop(x)
    row_ids = [list(dict.fromkeys(alias.get(x, x) for x in ids)) for ids in row_ids]
    rows = []
    for lid, d in rec.items():
        variants = names[lid].most_common()
        name = variants[0][0]
        m = re.search(r"\b(MC|UC|PS)$", name.replace(".", ""))
        d.update(name=name, type=m.group(1) if m else None,
                 name_variants=[v for v, _ in variants[1:]])
        rows.append(d)
    return pd.DataFrame(rows).sort_values("id").reset_index(drop=True), row_ids


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dcs", required=True)
    ap.add_argument("--data", default=str(ROOT / "src/data/lk-edu-data.json"))
    ap.add_argument("--gb", default=None, help="geoBoundaries LKA ADM4 (2019) GeoJSON, optional")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    sha = hashlib.sha256(Path(a.dcs).read_bytes()).hexdigest()
    dcs, footer = load_dcs(a.dcs)
    data = json.loads(Path(a.data).read_text(encoding="utf-8"))
    gn = pd.DataFrame(data["gnDivisions"])
    ds_leg = pd.DataFrame(data["dsDivisions"])
    ds_district = dict(zip(ds_leg.p_code, ds_leg.district_id))

    gb_names = None
    if a.gb:
        import geopandas as gpd
        gb = gpd.read_file(a.gb)[["shapeName", "geometry"]]
        pts = gpd.GeoDataFrame(gn[["p_code"]], crs=4326, geometry=gpd.points_from_xy(
            gn.location.map(lambda l: l["lng"]), gn.location.map(lambda l: l["lat"])))
        j = gpd.sjoin(pts, gb, how="left", predicate="within")
        j = j[~j.index.duplicated()]
        gb_names = dict(zip(j.p_code, j.shapeName.fillna("")))

    dsmap = map_ds(dcs, ds_leg)
    dcs, gn2, pairs = match_gns(dcs, gn, dsmap, gb_names)
    gn_district = {dcs.loc[i, "dcs_code"]: ds_district[dcs.loc[i, "pkg_ds"]] for i in dcs.index}
    councils, row_ids = parse_councils(dcs, gn_district)
    dcs["la_ids"] = row_ids

    # Crosswalk table
    xs = []
    matched_l = {}
    for i, rd in dcs.iterrows():
        if i in pairs:
            j, how = pairs[i]
            rl = gn2.loc[j]
            cls = classify(rd, rl, how)
            matched_l[j] = (i, cls)
            xs.append(dict(dcs_code=rd.dcs_code, package_code=rl.p_code, relation=cls,
                           dcs_name=rd.GND_Name, package_name=clean(rl["name"]),
                           geoboundaries_2019_name=(gb_names or {}).get(rl.p_code, ""),
                           dcs_ds=rd.DSD_Name, package_ds=dict(zip(ds_leg.p_code, ds_leg.name))[rl.pkg_ds],
                           gn_number=rd.GND_NUM, lg_code=rd.LG_Code, lg_name=rd.LG_Name,
                           la_ids=";".join(rd.la_ids), name_similarity=round(sim(rd.GND_Name, rl["name"]), 2)))
        else:
            xs.append(dict(dcs_code=rd.dcs_code, package_code="", relation="dcs_only",
                           dcs_name=rd.GND_Name, package_name="", geoboundaries_2019_name="",
                           dcs_ds=rd.DSD_Name, package_ds="", gn_number=rd.GND_NUM,
                           lg_code=rd.LG_Code, lg_name=rd.LG_Name, la_ids=";".join(rd.la_ids),
                           name_similarity=""))
    ds_names = dict(zip(ds_leg.p_code, ds_leg.name))
    for j, rl in gn2.iterrows():
        if j not in matched_l:
            xs.append(dict(dcs_code="", package_code=rl.p_code, relation="package_only",
                           dcs_name="", package_name=clean(rl["name"]),
                           geoboundaries_2019_name=(gb_names or {}).get(rl.p_code, ""),
                           dcs_ds="", package_ds=ds_names[rl.pkg_ds], gn_number="",
                           lg_code="", lg_name="", la_ids="", name_similarity=""))
    X = pd.DataFrame(xs).sort_values(["relation", "dcs_code", "package_code"]).reset_index(drop=True)

    # Code collisions: a code that names one GN in the DCS list and another GN in the package.
    pkg_by_code = dict(zip(gn2.p_code, gn2.index))
    coll = 0
    for i, rd in dcs.iterrows():
        j = pkg_by_code.get(rd.dcs_code)
        if j is not None and (i not in pairs or pairs[i][0] != j):
            coll += 1

    summary = dict(
        dcs_file_sha256=sha,
        dcs_rows=int(len(dcs)), dcs_footer_rows=int(len(footer)),
        package_rows=int(len(gn2)),
        package_rows_blank_name=int(gn2.blank.sum()),
        dcs_ds=int(dcs.dcs_ds.nunique()), package_ds=int(len(ds_leg)),
        ds_relations=dsmap.relation.value_counts().to_dict(),
        gn_relations=X.relation.value_counts().to_dict(),
        codes_naming_different_gn=int(coll),
        councils=int(len(councils)),
        councils_by_type=councils.type.value_counts().to_dict(),
        gn_with_more_than_one_council=int(sum(len(x) > 1 for x in row_ids)),
    )
    OUT.mkdir(parents=True, exist_ok=True)
    dsmap.to_csv(OUT / "dcs-2024-ds-crosswalk.csv", index=False)
    X.to_csv(OUT / "dcs-2024-gn-crosswalk.csv", index=False)
    c2 = councils.copy()
    c2["name_variants"] = c2.name_variants.map(lambda v: ";".join(v))
    for col in ["other_district_ids", "merged_codes"]:
        if col in c2:
            c2[col] = c2[col].map(lambda v: ";".join(v) if isinstance(v, list) else "")
    c2["n_gn"] = c2.id.map(collections.Counter(x for ids in row_ids for x in ids))
    c2["n_gn_shared"] = c2.id.map(collections.Counter(x for ids in row_ids if len(ids) > 1 for x in ids)).fillna(0).astype(int)
    c2.to_csv(OUT / "local-authorities.csv", index=False)
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    if a.dry_run:
        return

    # Update the dataset: add fields only.
    dcs_ds_for_pkg = collections.defaultdict(list)
    for _, r in dsmap.iterrows():
        dcs_ds_for_pkg[r.pkg_ds_code].append((r.dcs_ds_code, r.dcs_ds_name))
    for d in data["dsDivisions"]:
        lst = sorted(dcs_ds_for_pkg.get(d["p_code"], []))
        d["dcs_codes"] = [c for c, _ in lst]
        if len(lst) == 1 and norm(lst[0][1]) != norm(d["name"]):
            d["name_dcs"] = lst[0][1]
        elif len(lst) > 1:
            d["name_dcs"] = " + ".join(n for _, n in lst)
    for j, g in enumerate(data["gnDivisions"]):
        if j in matched_l:
            i, cls = matched_l[j]
            rd = dcs.loc[i]
            g["dcs_code"] = rd.dcs_code
            g["dcs_match"] = cls
            if rd.GND_NUM and not g.get("gn_code"):
                g["gn_code"] = rd.GND_NUM
            if norm(rd.GND_Name) != norm(g.get("name")):
                g["name_dcs"] = rd.GND_Name
            if clean(g.get("name")) == "":
                g["name"] = rd.GND_Name
            g["local_authority_ids"] = list(rd.la_ids)
        else:
            g["dcs_match"] = "not_in_dcs_2024"
    data["localAuthorities"] = [
        {k: v for k, v in dict(id=r.id, name=r["name"], type=r.type, district_id=r.district_id,
                                other_district_ids=r.get("other_district_ids") if isinstance(r.get("other_district_ids"), list) else None,
                                dcs_lg_code=r.dcs_lg_code,
                                name_variants=r.name_variants or None).items() if v is not None}
        for _, r in councils.iterrows()
    ]
    md = data["metadata"]
    md["total_local_authorities"] = len(councils)
    md["dcs_gn_list"] = dict(
        title="GN Division list with Local Authority (Master Registry of Census Blocks, MRCB-2024)",
        publisher="Department of Census and Statistics, Sri Lanka (Cartography Division)",
        as_at="2024-03-19", sha256=sha,
        obtained_from="third-party mirror of the official file (see docs/dcs-2024-reconciliation.md)",
    )
    Path(a.data).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
