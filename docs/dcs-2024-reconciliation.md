# GN divisions: lk-edu-geo against the DCS 2024 GN list

This note records how the package's 14,043 GN divisions were checked against
the Department of Census and Statistics (DCS) GN list, and what was added to
the package as a result. The script is `scripts/dcs/reconcile_dcs_2024.py`;
its outputs are in `data/reconciliation/`.

## The two lists

| | lk-edu-geo (before this change) | DCS GN list |
|---|---|---|
| Origin | OCHA COD-AB Sri Lanka, sheet `lka_admin4` (Survey Department, valid from 2022-08-16) | *GN Division list with Local Authority*, Master Registry of Census Blocks (MRCB-2024), as at 19 March 2024 |
| GN rows | 14,043 (65 with no English name) | 14,008 (serials 1 to 14,008, no gaps) plus 6 footer rows |
| DS divisions | 339 | 340 |
| Councils | none | 341 local authorities (29 MC, 36 UC, 276 PS) |

### Where the DCS file came from

The file `GNDList_Final.xlsx` (SHA-256
`c4d40c4478b306eebaba4aba3a0bf9be30d5f589d4d05440040be14524f363e0`) was taken
from a third-party mirror of the DCS publication, not from the DCS site, which
could not be reached from the build machine. Its hash matches a hash quoted by
third-party records of the official file, so it is a likely match to the
official file, not a proven one. Anyone with access to the DCS site should
download the file and compare the hash before relying on it.

DCS publishes reuse terms for its licensed microdata, but none were found for
this public file. For that reason the raw file is **not** committed here. Only
derived fields (codes, names, GN numbers and council links) are, with
attribution to DCS. If DCS terms turn out to forbid that, the fields below can
be dropped without affecting the rest of the package.

## What matched

| Relation | GNs | Meaning |
|---|---:|---|
| same_code_same_name | 12,934 | Same code, same name |
| same_code_spelling_differs | 471 | Same code, same GN, spelt differently (both spellings kept: `name` and `name_dcs`) |
| ds_code_renumbered | 384 | GN sits in a DS whose code changed between the lists; matched by name |
| gn_code_changed | 164 | Same DS, GN serial reshuffled; matched by name |
| package_name_blank_matched_by_2019_polygon_name | 22 | Package row had no name; matched through the name on the geoBoundaries 2019 polygon holding its point |
| same_code_name_differs | 10 | Same code, different name; listed below |
| same_code_package_name_blank | 6 | Same code, package row had no name; DCS name filled in |
| package_only | 52 | In the package, not in the DCS list |
| dcs_only | 17 | In the DCS list, not in the package |

DS divisions: 326 share a code, 12 were renumbered, and DCS splits one package
DS (Kalmunai, `LK5221`) into two (`LK5221` Kalmunai North Sub and `LK5224`
Kalmunai).

## Codes are not interchangeable

Because DS divisions were renumbered, **56 GN codes name a different GN in
each list**. For example DCS `LK2309` is Walapane, but package `LK2309` is
Nildandahinna; DCS `LK5115` is Eravur Town, but package `LK5115` is Eravur
Pattu. A DCS code must therefore never be looked up in `p_code`. The package
now keeps the DCS code separately (`dcs_code` on GNs, `dcs_codes` on DS
divisions), and `getGNDivisionByDcsCode()` looks it up correctly.

## The differences, in plain words

**Renumbered GNs (164).** All within one DS: Baddegama, Balangoda, Hikkaduwa,
Rathgama, Wanduramba, Kaltota, Kuruvita, Galewela, Eheliyagoda and Dambulla.
The GN is the same place with a different serial.

**Same code, different name (10).** Kompagngnaweediya / Slave Island (the same
place, Sinhala and English names); Pothupitiya North / Kuda Waskaduwa South;
Pahala Yatigala / Yatigala Pahala; Neeraviyady / Vannarponnai N.E. (South);
Pandiruppu 02; Pothuvil 02 Unit II / Unit 3 and Unit I / Unit 2; Kimbulwana Oya
Unit 3; Thulana Track 18 / Track 13,18; Track 12 / Yaya 12; Kottagoda /
Imbulgoda. These keep their package name, with the DCS name in `name_dcs`.

**In the package only (52).** Five GNs in Naula DS (Medapihilla, Kadawatha,
Galporugolla, Elagamuwa, Kambarawa) and eight in Laggala DS (Ganga Henwala,
Karadamulla, Gonawala, Laggala Pallegama, Miniranketiya, Rawanagama, Imaduwa,
Rambukoluwa) are absent from the DCS list, which has no gaps in its serials, so
they were probably merged or renamed by 2024. Karuwakerni and Eravur 06 are also
absent. The rest are package rows with no English name, mostly in Batticaloa,
Ampara and Matale. In Matale some of these blank rows sit, by their point, in a
GN that DCS places in a neighbouring DS (for example package `LK2206125`, blank,
in Dambulla DS, lies in the 2019 polygon "Kirigalpotta", which DCS lists in
Matale DS). These rows are marked `dcs_match: "not_in_dcs_2024"` and get no
council.

**In the DCS list only (17).** Kiralessa, Aluthwatta, Kirigalpotta and Aluthwela
(Matale); Kokuthoduvai South; Ellainagar, Eravur 04 and Eravur 05 (Eravur Town);
six in Kalmunai (Periyaneelavanai Muslim Section twice, Maruthamunai 04 and 06,
Natpiddimunai (M.P) 02 and 04, Kalmunaikudi 12); Horombuwa; Pussellawa. These
are newer or split GNs. They are listed in `dcs-2024-gn-crosswalk.csv` but are
**not** added to `gnDivisions`, to avoid creating rows with no point and no
Survey Department code.

## Councils

Each GN found in the DCS list now carries `local_authority_ids`. A GN that DCS
assigns to two councils (written "11/34" in the list) keeps both; **134 GNs**
are shared like this, and the package does not pick one. Council ids are
`LA_<DCS district code>_<DCS council code>`, for example `LA_LK11_11` (Colombo
MC). One council, Vavuniya North PS, appears in two districts in the DCS list
and is kept as one council with `other_district_ids`.

68 of the 341 councils have GNs in more than one DS division, so councils do
not nest inside DS divisions.

## How the matching works

1. DS divisions are paired within each district by code, then by name.
2. GNs are paired within each paired DS by name, refusing pairs whose numbers
   differ (Eravur 03 is not Eravur 04) or whose community marker differs
   (Muslim and Tamil divisions of the same name).
3. Remaining GNs are paired by identical code where the names agree.
4. Package rows with no name are paired through the name on the geoBoundaries
   2019 polygon that holds the row's point.

Re-run with:

```sh
python3 scripts/dcs/reconcile_dcs_2024.py --dcs sources/dcs/GNDList_Final.xlsx \
  --gb sources/geoboundaries/geoBoundaries-LKA-ADM4_simplified.geojson
```

`sources/` is git-ignored; place the files there first.
