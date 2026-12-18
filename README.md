# Sri Lanka Edu & Geo Data (`@intuitui-labs/lk-edu-geo`)

> [!NOTE]
> **Repository Status: Stalled (2026-11-27)**  
> Active development on this repository is paused indefinitely because the primary maintainer is unavailable (bus factor).

[![CI](https://github.com/intuitui-labs/lk-edu-geo/actions/workflows/ci.yml/badge.svg)](https://github.com/intuitui-labs/lk-edu-geo/actions/workflows/ci.yml)
[![npm](https://img.shields.io/npm/v/@intuitui-labs/lk-edu-geo?style=flat-square&color=blue)](https://www.npmjs.com/package/@intuitui-labs/lk-edu-geo)
[![TypeScript](https://img.shields.io/badge/TypeScript-7.0.2-blue.svg?style=flat-square)](https://www.typescriptlang.org/)
[![Vitest 5](https://img.shields.io/badge/tested%20with-Vitest%205-729B1B.svg?style=flat-square)](https://vitest.dev/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=flat-square)](https://opensource.org/licenses/MIT)

> **Sri Lanka educational zones, divisions, schools, districts, provinces, and GN divisions open dataset and validation engine.**

---

## 📦 Installation & Usage

```bash
pnpm add @intuitui-labs/lk-edu-geo
```

### Tree-Shakable Usage
```typescript
import { 
  getProvinces, 
  getDistricts, 
  getSchools, 
  getSchoolByCensusNo,
  searchSchools 
} from '@intuitui-labs/lk-edu-geo';

const provinces = getProvinces(); // 9 provinces
const districts = getDistricts(); // 25 districts
```

### Local authorities (councils)

Each GN division carries the council or councils it belongs to, from the
Department of Census and Statistics GN list as at 19 March 2024. A GN that DCS
assigns to two councils keeps both.

```typescript
import {
  getLocalAuthorities,
  getLocalAuthoritiesByGNDivision,
  getGNDivisionsByLocalAuthority,
  getGNDivisionByDcsCode,
} from '@intuitui-labs/lk-edu-geo';

getLocalAuthorities();               // 341 councils (29 MC, 36 UC, 276 PS)
getLocalAuthorities('D_11');         // councils in Colombo district
getLocalAuthoritiesByGNDivision('GN_LK1206200'); // a GN shared by two councils
getGNDivisionByDcsCode('LK2302005'); // DCS codes differ from p_code where DS divisions were renumbered
```

`gnDivisions[].dcs_match` says how each GN relates to the DCS list. See
[docs/dcs-2024-reconciliation.md](docs/dcs-2024-reconciliation.md) for the
differences between the two lists, and [boundaries/](boundaries/README.md) for
boundary layers (kept in the repository, not in the npm package).

### Data sources

- GN divisions and their codes: OCHA COD-AB Sri Lanka, Survey Department of Sri
  Lanka (CC BY-IGO).
- Council links, DCS codes and GN numbers: Department of Census and Statistics,
  *GN Division list with Local Authority* (MRCB-2024), as at 19 March 2024.

---

## 🛠️ Development & Quality Gates

```bash
pnpm run check-types
pnpm test
pnpm run build
```

---

## 📄 License
MIT © Intuitui Labs.
