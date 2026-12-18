import { describe, expect, it } from 'vitest';
import {
  getAllGNDivisions,
  getDSDivisions,
  getGNDivisionByDcsCode,
  getGNDivisionsByLocalAuthority,
  getLocalAuthorities,
  getLocalAuthoritiesByGNDivision,
  getLocalAuthorityById,
} from '../src/index.js';

describe('local authorities (DCS GN list, 19 March 2024)', () => {
  it('has 341 councils: 29 MC, 36 UC, 276 PS', () => {
    const all = getLocalAuthorities();
    expect(all.length).toBe(341);
    const byType = (t: string) => all.filter((la) => la.type === t).length;
    expect(byType('MC')).toBe(29);
    expect(byType('UC')).toBe(36);
    expect(byType('PS')).toBe(276);
    expect(new Set(all.map((la) => la.id)).size).toBe(341);
  });

  it('links every council to at least one GN and every link to a real council', () => {
    const gns = getAllGNDivisions();
    const used = new Set(gns.flatMap((g) => g.local_authority_ids ?? []));
    for (const la of getLocalAuthorities()) expect(used.has(la.id)).toBe(true);
    for (const id of used) expect(getLocalAuthorityById(id)).toBeDefined();
  });

  it('gives a council to every GN found in the DCS list and none to the others', () => {
    for (const g of getAllGNDivisions()) {
      if (g.dcs_match === 'not_in_dcs_2024') {
        expect(g.local_authority_ids).toBeUndefined();
        expect(g.dcs_code).toBeUndefined();
      } else {
        expect(g.local_authority_ids?.length).toBeGreaterThan(0);
        expect(g.dcs_code).toMatch(/^LK\d{7}$/);
      }
    }
  });

  it('keeps DCS codes unique', () => {
    const codes = getAllGNDivisions()
      .map((g) => g.dcs_code)
      .filter(Boolean);
    expect(new Set(codes).size).toBe(codes.length);
  });

  it('marks shared GNs with both councils instead of picking one', () => {
    const las = getLocalAuthoritiesByGNDivision('GN_LK1206200');
    expect(las.map((la) => la.name).sort()).toEqual(['Katana PS', 'Katunayaka - Seeduwa UC']);
    const shared = getAllGNDivisions().filter((g) => (g.local_authority_ids?.length ?? 0) > 1);
    expect(shared.length).toBe(134);
  });

  it('keeps one council that reaches into a second district', () => {
    const vn = getLocalAuthorities().find((la) => la.name === 'Vavuniya North PS');
    expect(vn?.other_district_ids?.length).toBe(1);
    expect(getGNDivisionsByLocalAuthority(vn!.id).length).toBe(25);
    expect(getLocalAuthorities(vn!.other_district_ids![0]).some((la) => la.id === vn!.id)).toBe(true);
  });

  it('resolves renumbered DCS codes without confusing them with package codes', () => {
    // Kothmale West: DCS DS LK2302, package DS LK2321.
    expect(getGNDivisionByDcsCode('LK2302005')?.id).toBe('GN_LK2321005');
    // DCS DS LK2309 is Walapane; package DS LK2309 is Nildandahinna.
    const walapane = getDSDivisions().find((d) => d.dcs_codes?.includes('LK2309'));
    expect(walapane?.name).toBe('Walapane');
    expect(walapane?.p_code).toBe('LK2324');
  });

  it('records the DCS split of Kalmunai into two divisions', () => {
    const k = getDSDivisions().find((d) => d.p_code === 'LK5221');
    expect(k?.dcs_codes).toEqual(['LK5221', 'LK5224']);
  });
});
