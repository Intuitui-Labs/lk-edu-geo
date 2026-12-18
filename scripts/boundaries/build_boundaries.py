"""Build boundary layers for lk-edu-geo (writes boundaries/*.geojson).

Sources (not committed; see boundaries/README.md):
  --admin3  OCHA COD-AB Sri Lanka lka_admin3 shapefile (Survey Department,
            valid from 2022-08-16, CC BY-IGO). Gives DS, district, province.
  --gn      geoBoundaries LKA ADM4 2019 simplified GeoJSON (CC BY 3.0 IGO).
            Stand-in for GN polygons until the current COD-AB lka_admin4
            geometry is available.

GN polygons carry no codes, so each polygon is given a package GN only when
its name matches a package GN in the same DS (DS taken from the 2022 DS
polygon holding the GN polygon's representative point). Unmatched polygons
are kept with gn_id empty. Council polygons are dissolved from GN polygons
that belong to exactly one council; GNs shared by two councils are written
to a separate layer, not split.

Usage: python3 scripts/boundaries/build_boundaries.py --admin3 PATH --gn PATH
"""
import argparse
import difflib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import geopandas as gpd
import pandas as pd
import shapely
from shapely import coverage_simplify, set_precision

ROOT = Path(__file__).resolve().parents[2]


def norm(s):
    s = unicodedata.normalize('NFKD', str(s or '')).lower()
    s = re.sub(r'[^a-z0-9 ]+', ' ', s)
    s = re.sub(r'\b(east|west|north|south)\b', lambda m: m.group(1)[0], s)
    return re.sub(r'\s+', ' ', s).strip()


def digits(s):
    return re.findall(r'\d+', str(s or ''))


def write(gdf, name, precision):
    gdf = gdf.copy()
    gdf['geometry'] = set_precision(gdf.geometry.values, precision, mode='valid_output')
    path = ROOT / 'boundaries' / f'{name}.geojson'
    path.parent.mkdir(exist_ok=True)
    if path.exists():
        path.unlink()
    gdf.to_file(path, driver='GeoJSON', COORDINATE_PRECISION=5, RFC7946='YES', WRITE_NAME='NO')
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--admin3', required=True)
    ap.add_argument('--gn', required=True)
    ap.add_argument('--data', default=str(ROOT / 'src/data/lk-edu-data.json'))
    ap.add_argument('--ds-tolerance', type=float, default=0.0005)
    a = ap.parse_args()

    data = json.loads(Path(a.data).read_text())
    prov_by_name = {norm(p['name']): p['id'] for p in data['provinces']}
    dist_by_name = {norm(d['name']): d['id'] for d in data['districts']}
    ds_by_code = {d['p_code']: d for d in data['dsDivisions']}
    stats = {}

    # ---- DS, district, province from COD-AB admin3 --------------------------
    a3 = gpd.read_file(a.admin3).to_crs(4326)
    a3 = a3.rename(columns={'adm3_srcid': 'p_code'})
    a3['geometry'] = coverage_simplify(a3.geometry.values, a.ds_tolerance)
    ds = gpd.GeoDataFrame({
        'id': [ds_by_code[c]['id'] if c in ds_by_code else None for c in a3.p_code],
        'p_code': a3.p_code,
        'name': a3.adm3_name,
        'name_si': a3.adm3_name1,
        'name_ta': a3.adm3_name2,
        'district_id': [dist_by_name.get(norm(n)) for n in a3.adm2_name],
        'district_p_code': a3.adm2_srcid,
        'province_id': [prov_by_name.get(norm(n)) for n in a3.adm1_name],
        'province_p_code': a3.adm1_srcid,
    }, geometry=a3.geometry, crs=4326)
    stats['ds'] = {'polygons': len(ds), 'without_package_id': int(ds.id.isna().sum()),
                   'package_ds_without_polygon': sorted(set(ds_by_code) - set(ds.p_code))}
    write(ds, 'ds-divisions', 1e-5)
    dist = ds.dissolve(by=['district_id', 'district_p_code', 'province_id'], as_index=False)[
        ['district_id', 'district_p_code', 'province_id', 'geometry']]
    dist = dist.merge(pd.DataFrame(data['districts'])[['id', 'name']], left_on='district_id', right_on='id').drop(columns='id')
    write(dist, 'districts', 1e-5)
    prov = ds.dissolve(by=['province_id', 'province_p_code'], as_index=False)[['province_id', 'province_p_code', 'geometry']]
    prov = prov.merge(pd.DataFrame(data['provinces'])[['id', 'name']], left_on='province_id', right_on='id').drop(columns='id')
    write(prov, 'provinces', 1e-5)
    stats['districts'] = len(dist)
    stats['provinces'] = len(prov)

    # ---- GN stand-in polygons -----------------------------------------------
    gb = gpd.read_file(a.gn).to_crs(4326)
    gb['geometry'] = shapely.make_valid(gb.geometry.values)
    pts = gpd.GeoDataFrame(gb[['shapeID']], geometry=gb.representative_point(), crs=4326)
    j = gpd.sjoin(pts, ds[['p_code', 'geometry']], how='left', predicate='within')
    j = j[~j.index.duplicated()]
    gb['ds_p_code'] = j['p_code']

    gns_by_ds = defaultdict(list)
    for g in data['gnDivisions']:
        if g.get('p_code'):
            gns_by_ds[g['ds_division_id'].replace('DS_', '')].append(g)
    gn_by_id = {g['id']: g for g in data['gnDivisions']}

    assigned, basis = [], []
    for _, row in gb.iterrows():
        cands = gns_by_ds.get(row.ds_p_code, [])
        n = norm(row.shapeName)
        best, score = None, 0.0
        for g in cands:
            for nm in {g.get('name'), g.get('name_dcs')}:
                if not nm or digits(nm) != digits(row.shapeName):
                    continue
                s = difflib.SequenceMatcher(None, n, norm(nm)).ratio()
                if s > score:
                    best, score = g, s
        if best is not None and score >= 0.85:
            assigned.append(best['id']); basis.append('name_in_ds')
        else:
            assigned.append(None); basis.append('unmatched')
    gb['gn_id'] = assigned
    gb['match'] = basis
    # one package GN claimed by several polygons: keep none of them as identity
    dup = gb.gn_id.dropna().duplicated(keep=False)
    dup_ids = set(gb.gn_id.dropna()[dup])
    gb.loc[gb.gn_id.isin(dup_ids), 'match'] = 'ambiguous'
    gb.loc[gb.gn_id.isin(dup_ids), 'gn_id'] = None
    ids = [i if isinstance(i, str) else None for i in gb.gn_id]

    gn = gpd.GeoDataFrame({
        'gn_id': ids,
        'p_code': [gn_by_id[i]['p_code'] if i else None for i in ids],
        'dcs_code': [gn_by_id[i].get('dcs_code') if i else None for i in ids],
        'name_2019': gb.shapeName,
        'ds_p_code': gb.ds_p_code,
        'match': gb.match,
        'local_authority_ids': [','.join(gn_by_id[i].get('local_authority_ids') or []) if i else None for i in ids],
        'geoboundaries_id': gb.shapeID,
    }, geometry=gb.geometry, crs=4326)
    stats['gn'] = {'polygons': len(gn), 'match': dict(Counter(gn.match)),
                   'package_gns': len(data['gnDivisions']),
                   'package_gns_with_polygon': int(gn.gn_id.notna().sum())}
    write(gn, 'gn-divisions-2019-standin', 1e-5)

    # ---- councils dissolved from whole GNs ----------------------------------
    las = {la['id']: la for la in data['localAuthorities']}
    whole = gn[gn.local_authority_ids.notna() & ~gn.local_authority_ids.fillna('').str.contains(',')
               & (gn.local_authority_ids != '')].copy()
    shared = gn[gn.local_authority_ids.fillna('').str.contains(',')].copy()
    council = whole.dissolve(by='local_authority_ids', as_index=False, aggfunc={'gn_id': 'count'})
    council = council.rename(columns={'local_authority_ids': 'id', 'gn_id': 'n_gn_polygons'})
    n_gn_list = Counter(i for g in data['gnDivisions'] if len(g.get('local_authority_ids') or []) == 1
                        for i in g['local_authority_ids'])
    council['name'] = [las[i]['name'] for i in council.id]
    council['type'] = [las[i]['type'] for i in council.id]
    council['district_id'] = [las[i]['district_id'] for i in council.id]
    council['n_whole_gn_in_list'] = [n_gn_list[i] for i in council.id]
    council['complete'] = council.n_gn_polygons == council.n_whole_gn_in_list
    council = council[['id', 'name', 'type', 'district_id', 'n_gn_polygons', 'n_whole_gn_in_list', 'complete', 'geometry']]
    write(council, 'local-authorities-provisional', 1e-5)
    write(shared[['gn_id', 'p_code', 'dcs_code', 'name_2019', 'local_authority_ids', 'geometry']],
          'gn-shared-between-councils', 1e-5)
    stats['councils'] = {'polygons': len(council), 'of': len(las),
                         'complete': int(council.complete.sum()),
                         'shared_gn_polygons': len(shared)}

    # GN polygons (2019) vs DS polygons (2022): how much of each GN lies outside its DS
    m = gn[gn.ds_p_code.notna()].to_crs(5235)
    dsm = ds.set_index('p_code').to_crs(5235)
    out = []
    for _, r in m.iterrows():
        g = r.geometry
        if g.area == 0:
            continue
        inside = g.intersection(dsm.loc[r.ds_p_code].geometry).area
        out.append(1 - inside / g.area)
    s = pd.Series(out)
    stats['gn2019_vs_ds2022'] = {'gn_polygons': len(s), 'over_5pct_outside_ds': int((s > 0.05).sum()),
                                 'over_25pct_outside_ds': int((s > 0.25).sum()),
                                 'median_share_outside': round(float(s.median()), 4)}

    sizes = {p.name: p.stat().st_size for p in sorted((ROOT / 'boundaries').glob('*.geojson'))}
    stats['file_bytes'] = sizes
    (ROOT / 'boundaries' / 'build-summary.json').write_text(json.dumps(stats, indent=2) + '\n')
    print(json.dumps(stats, indent=2))


if __name__ == '__main__':
    main()
