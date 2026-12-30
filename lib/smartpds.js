// lib/smartpds.js
// SmartPDS Key Register से फुल RC सूची निकालना

const KEYREGISTER_ENDPOINT = 'https://smartpds.up.gov.in/Epos_Spring/KeyRegister/getfpsKeyRegisterCardsList';

export async function fetchKeyRegister({ fpsId, month, year, distCode, afsoCode }, retries = 2) {
  const headers = {
    'Accept': 'application/json, text/plain, */*',
    'Content-Type': 'application/json;charset=UTF-8',
    'Origin': 'https://smartpds.up.gov.in',
    'Referer': 'https://smartpds.up.gov.in/Epos_Spring/'
  };
  if (process.env.SMARTPDS_COOKIE) headers.Cookie = process.env.SMARTPDS_COOKIE;

  const payload = { month, year, dist_code: distCode, afso_code: afsoCode, fps_id: fpsId };

  for (let attempt = 0; ; attempt++) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 30000);
    let response, text, data;
    try {
      response = await fetch(KEYREGISTER_ENDPOINT, {
        method: 'POST',
        headers,
        body: JSON.stringify(payload),
        signal: ctrl.signal
      });
      text = await response.text();
    } finally {
      clearTimeout(timer);
    }

    try {
      data = JSON.parse(text);
    } catch {
      if (attempt >= retries) {
        throw new Error('SmartPDS Key Register ने JSON response नहीं दिया।');
      }
      await new Promise(r => setTimeout(r, 800 * (attempt + 1)));
      continue;
    }

    if (!response.ok || String(data.rep_code) !== '200' || !Array.isArray(data.data)) {
      if (attempt >= retries) {
        throw new Error(data.rep_message || `SmartPDS Key Register असफल (HTTP ${response.status})`);
      }
      await new Promise(r => setTimeout(r, 800 * (attempt + 1)));
      continue;
    }

    const records = data.data.map(r => ({
      rc_id: String(r.rc_id ?? '').trim(),
      units: r.units ?? '',
      family_head: r.family_head ?? '',
      scheme_name_en: r.scheme_name_en ?? '',
      schemeCode: normalizeScheme(r.scheme_name_en),
      'Wheat-12': r['Wheat-12'],
      'FRice-12': r['FRice-12'],
      'Sugar-12': r['Sugar-12']
    }));

    return { header: data.heading || data.header || '', records };
  }
}

// Scheme को सामान्यीकृत करना — PHH / AAY
export function normalizeScheme(s) {
  const v = String(s || '').trim().toUpperCase();
  if (v.includes('AAY') || v.includes('अन्त') || v.includes('अंत') || v.includes('ANTYODAYA')) return 'AAY';
  if (v.includes('PHH') || v.includes('पात्र')) return 'PHH';
  return v;
}