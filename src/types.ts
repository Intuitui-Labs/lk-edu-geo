/**
 * ID Formats:
 * Province: P_XX (e.g., P_01)
 * District: D_XXXX (e.g., D_0101)
 * Postal Unit: POST_XXXXX (e.g., POST_00100)
 * Edu Zone: Z_XXXX (e.g., Z_0101)
 * Edu Division: DIV_XXXXXX (e.g., DIV_010101)
 * School: SCH_XXXXXXX (e.g., SCH_0000001)
 */

export type SchoolType =
  | 'National'
  | 'Provincial'
  | 'Pirivena'
  | 'International'
  | 'Semi-Government';
export type Medium = 'Sinhala' | 'Tamil' | 'English' | 'Mixed';
export type Level = 'Primary' | 'Secondary' | 'Mixed';
export type Gender = 'Boys' | 'Girls' | 'Mixed';
export type Status = 'Active' | 'Closed' | 'Merged';
export type Religion = 'Buddhist' | 'Hindu' | 'Catholic' | 'Christian' | 'Muslim' | 'Other';

export interface Province {
  id: string; // P_1 (Western)
  name: string;
  name_si?: string;
  name_ta?: string;
  mnemonic?: string;
}

export interface District {
  id: string; // D_11 (Colombo)
  province_id: string;
  name: string;
  name_si?: string;
  name_ta?: string;
  mnemonic?: string;
}

/**
 * Administrative: Divisional Secretariat (Phase 4)
 */
export interface DSDivision {
  id: string; // DS_LK1103 (Colombo DS)
  district_id: string;
  name: string;
  name_si?: string;
  name_ta?: string;
  p_code: string; // Official Survey Dept P-Code
  /**
   * DS code(s) used for this division in the DCS GN list (as at 19 March 2024).
   * Usually equal to `p_code`; differs where DCS renumbered the DS. Two codes where DCS
   * splits this division (Kalmunai: LK5221 Kalmunai North Sub + LK5224 Kalmunai).
   * NOTE: a DCS DS code can name a *different* division here (DCS LK2309 = Walapane,
   * package LK2309 = Nildandahinna), so never look DCS codes up in `p_code`.
   */
  dcs_codes?: string[];
  /** DS name as spelled in the DCS list, when it differs. */
  name_dcs?: string;
}

/**
 * How a package GN row relates to the DCS GN list (as at 19 March 2024).
 * See docs/dcs-2024-reconciliation.md.
 */
export type DcsMatch =
  | 'same_code_same_name'
  | 'same_code_spelling_differs'
  | 'same_code_name_differs'
  | 'same_code_package_name_blank'
  | 'ds_code_renumbered'
  | 'gn_code_changed'
  | 'package_name_blank_matched_by_2019_polygon_name'
  | 'not_in_dcs_2024';

/**
 * Administrative: Local Authority (council): Municipal Council (MC), Urban Council (UC)
 * or Pradeshiya Sabha (PS), from the DCS GN list (as at 19 March 2024).
 */
export interface LocalAuthority {
  id: string; // LA_LK11_11 = LA_<DCS district pcode>_<DCS LG code>
  name: string;
  type: 'MC' | 'UC' | 'PS';
  district_id: string; // district holding most of its GNs
  other_district_ids?: string[]; // e.g. Vavuniya North PS also covers GNs in Mullaitivu district
  dcs_lg_code: string;
  name_variants?: string[];
}

/**
 * Administrative: Grama Niladhari (Phase 4)
 */
export interface GNDivision {
  id: string; // GN_LK1103005
  ds_division_id: string;
  district_id?: string;
  name: string;
  name_si?: string;
  name_ta?: string;
  p_code: string; // Official Survey Dept P-Code
  gn_code?: string; // GN number, e.g. "123A" (from the DCS list where available)
  location?: {
    lat: number;
    lng: number;
  };
  /** Code of this GN in the DCS list (LK + GND_UID). May differ from `p_code`. */
  dcs_code?: string;
  /** GN name as spelled in the DCS list, when it differs from `name`. */
  name_dcs?: string;
  dcs_match?: DcsMatch;
  /**
   * Council(s) whose area includes this GN. Two or more ids mean the GN is shared between
   * councils (DCS lists it under both); it is not assigned to one of them.
   */
  local_authority_ids?: string[];
}

/**
 * Administrative: Postal Unit (Post Office / Town)
 */
export interface PostalUnit {
  id: string; // POST_00100
  district_id: string;
  city: string;
  postal_code: string;
  location?: {
    lat: number;
    lng: number;
  };
}

/**
 * Educational: Zone (Province -> Zone)
 */
export interface Zone {
  id: string; // Z_101
  province_id: string;
  name: string;
  name_si?: string;
  name_ta?: string;
}

/**
 * Educational: Division (Zone -> Division)
 */
export interface Division {
  id: string; // DIV_10101
  zone_id: string;
  name: string;
  name_si?: string;
  name_ta?: string;
}

export interface School {
  id: string; // SCH_00001
  census_no: string;
  name: string;
  type: string;
  category: string;
  gender: string;
  postal_code: string;
  address: string;
  location: {
    province_id: string;
    district_id: string;
    postal_unit_id?: string;
    ds_division_id?: string; // Linked by P-Code mapping in Phase 4
    gn_division_id?: string; // Linked by P-Code mapping in Phase 4
  };
  jurisdiction: {
    zone_id: string;
    division_id: string;
  };
  contact?: {
    tel?: string;
    email?: string;
  };
  medium?: string;
  grade_span?: string;
  status?: string;
  religion?: string;
  website?: string;
  socio_economic_tier?: string;
  total_students?: number;
  students_boys?: number;
  students_girls?: number;
  total_teachers?: number;
  difficulty_level?: string;
  properties?: Record<string, any>;
}

/**
 * Root data structure for serialized file
 */
export interface LKEduData {
  provinces: Province[];
  districts: District[];
  dsDivisions: DSDivision[];
  gnDivisions: GNDivision[];
  postalUnits: PostalUnit[];
  zones: Zone[];
  divisions: Division[];
  schools: School[];
  localAuthorities: LocalAuthority[];
  metadata: {
    version: string;
    last_updated: string;
    source: string;
    total_schools: number;
    total_gn_divisions: number;
    total_postal_towns?: number;
    total_local_authorities?: number;
    dcs_gn_list?: {
      title: string;
      publisher: string;
      as_at: string;
      sha256: string;
      obtained_from: string;
    };
  };
}
