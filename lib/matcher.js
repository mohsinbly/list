// lib/matcher.js
// NFSA मास्क्ड सूची और SmartPDS Key Register को मिलाना

import { splitMaskedRc, rcSuffix } from './parser.js';
import { normalizeScheme } from './smartpds.js';

export function matchRecords(nfsaMembers, keyRegisterRecords, options = {}) {
  const { strictScheme = false } = options;

  // Key Register index: suffix + units + scheme -> [rc_id]
  const index = new Map();
  for (const kr of keyRegisterRecords) {
    const suffix = rcSuffix(kr.rc_id);
    const units = Number(kr.units);
    const scheme = normalizeScheme(kr.scheme_name_en);
    const key = `${suffix}|${units}|${scheme}`;
    if (!index.has(key)) index.set(key, []);
    index.get(key).push(kr);

    // suffix + units (scheme-agnostic)
    const key2 = `${suffix}|${units}`;
    if (!index.has(key2)) index.set(key2, []);
    index.get(key2).push(kr);
  }

  const results = [];

  for (const m of nfsaMembers) {
    const { prefix, suffix } = splitMaskedRc(m.maskedRc);
    const units = Number(m.units);

    // 1) Scheme-सहित सटीक मैच
    const exact = index.get(`${suffix}|${units}`) || [];
    const exactByScheme = exact.filter(kr => kr.schemeCode && kr.rc_id.startsWith(prefix));

    let matched = null;
    let ambiguous = false;
    let candidates = [];

    if (exactByScheme.length === 1) {
      matched = exactByScheme[0];
    } else if (exactByScheme.length > 1) {
      ambiguous = true;
      candidates = exactByScheme;
    } else {
      // 2) Scheme-रहित मैच (prefix + suffix + units)
      const loose = exact.filter(kr => kr.rc_id.startsWith(prefix));
      if (loose.length === 1) {
        matched = loose[0];
      } else if (loose.length > 1) {
        ambiguous = true;
        candidates = loose;
      }
    }

    results.push({
      ...m,
      fullRc: matched ? matched.rc_id : '',
      scheme: matched ? (matched.schemeCode || normalizeScheme(matched.scheme_name_en)) : '',
      schemeName: matched ? matched.scheme_name_en : '',
      matched: !!matched,
      ambiguous,
      candidates: candidates.map(c => c.rc_id)
    });
  }

  return results;
}

export function summarize(results) {
  const total = results.length;
  const matched = results.filter(r => r.matched).length;
  const ambiguous = results.filter(r => r.ambiguous && !r.matched).length;
  const unmatched = results.filter(r => !r.matched && !r.ambiguous).length;
  return { total, matched, ambiguous, unmatched };
}