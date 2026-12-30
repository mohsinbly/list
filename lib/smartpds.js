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
  // Vercel Environment Variable में इनमें से कोई एक format स्वीकार है:
  // JSESSIONID=...  या केवल JSESSIONID की value.
  // Session cookie को source code में hard-code न करें.
  const cookie = normalizeSmartPdsCookie(process.env.SMARTPDS_COOKIE);
  if (cookie) headers.Cookie = cookie;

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

// SMARTPDS_COOKIE को सुरक्षित रूप से Cookie header के format में बदलता है.
function normalizeSmartPdsCookie(value) {
  const raw = String(value || '').trim();
  if (!raw) return '';

  // यदि पूरा Cookie header paste हुआ हो तो prefix हटाएँ.
  const withoutHeader = raw.replace(/^cookie\\s*:\\s*/i, '').trim();

  // पहले से JSESSIONID= मौजूद है तो वैसा ही रखें.
  if (/(^|;\\s*)JSESSIONID=/i.test(withoutHeader)) return withoutHeader;

  // केवल session value दी गई हो तो नाम जोड़ें.
  return `JSESSIONID=${withoutHeader}`;
}
