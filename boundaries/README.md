# Boundary layers (not part of the npm package)

These GeoJSON files sit outside the published package (`package.json` `files`
lists only `dist`, `data`, `README.md`). They are built by
`scripts/boundaries/build_boundaries.py`; `build-summary.json` records the
counts from the last build. Coordinates are WGS 84, rounded to 5 decimals
(about 1 m).

| File | Features | Source | Status |
|---|---:|---|---|
| `provinces.geojson` | 9 | Dissolved from DS polygons | Official geometry, simplified |
| `districts.geojson` | 25 | Dissolved from DS polygons | Official geometry, simplified |
| `ds-divisions.geojson` | 339 | OCHA COD-AB Sri Lanka `lka_admin3`, Survey Department, valid from 2022-08-16 | Official geometry, simplified (shared edges kept) |
| `gn-divisions-2019-standin.geojson` | 14,044 | geoBoundaries LKA ADM4 (2019), simplified | **Stand-in.** Older than the package's GN list |
| `local-authorities-provisional.geojson` | 337 of 341 | Dissolved from the GN stand-in, using the DCS 2024 council links | **Provisional** |
| `gn-shared-between-councils.geojson` | 132 | GN stand-in polygons whose GN DCS assigns to two councils | Not split |

## Licences and attribution

- **COD-AB Sri Lanka** (DS, district, province): OCHA, source Survey Department
  of Sri Lanka, licence CC BY-IGO. Attribute: "Survey Department of Sri Lanka;
  OCHA COD-AB".
- **geoBoundaries LKA ADM4** (GN stand-in): Runfola et al., geoBoundaries,
  source OCHA ROAP and Survey Department of Sri Lanka, licence CC BY 3.0 IGO.
- **Council links**: Department of Census and Statistics, GN list with Local
  Authority, as at 19 March 2024 (see `docs/dcs-2024-reconciliation.md`).

## Why the GN and council layers are provisional

The current official GN polygons are in COD-AB `lka_admin4` (the same source as
the package's GN list), but they could not be downloaded when these files were
built. The 2019 geoBoundaries polygons carry no codes, so each polygon was
given a package GN only when its name matched a GN in the same DS:

- 13,822 polygons matched one package GN by name;
- 185 matched none, 81 of them because their centre point lies outside every
  2022 DS polygon;
- 37 matched a GN that another polygon also matched; all such polygons are kept
  with `gn_id` empty.

The 2019 polygons also disagree with the 2022 DS lines: 3,342 GN polygons have
more than 5% of their area outside their own DS, 557 more than 25%, and 2.9% of
all GN area lies outside its own DS. Council polygons built from them inherit
both problems: 337 councils have a polygon, and 254 of those include every GN
the DCS list assigns to them alone. Each council feature says so in
`complete`. GNs shared by two councils are left out of both councils and kept
in their own layer, because the DCS list does not say where the line between
the two councils runs.

Replacing `gn-divisions-2019-standin.geojson` with `lka_admin4` (joined on
`p_code`) and re-running the build would remove the name matching, the 2019/2022
mismatch and most of the incomplete councils.

## Rebuild

```sh
python3 scripts/boundaries/build_boundaries.py \
  --admin3 sources/cod-ab/lka_admin3.shp \
  --gn sources/geoboundaries/geoBoundaries-LKA-ADM4_simplified.geojson
```

Needs Python with geopandas and shapely 2.1 or newer.
