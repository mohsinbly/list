// lib/parser.js
// NFSA HTML से सदस्य सूची parse करना

function cleanHtml(s) {
  return String(s || '')
    .replace(/<[^>]+>/g, '')
    .replace(/&nbsp;/g, ' ')
    .replace(/&amp;/g, '&')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/\s+/g, ' ')
    .trim();
}

// मास्क्ड RC से prefix (पहले 4) और suffix (अंतिम 2) निकालना
export function splitMaskedRc(masked) {
  const s = String(masked || '').trim();
  const prefix = s.slice(0, 4);
  const suffix = s.slice(-2);
  return { prefix, suffix };
}

// RC का अंतिम 2 अंक
export function rcSuffix(rc) {
  const s = String(rc || '').trim();
  return s.slice(-2);
}

export function parseMemberTable(html) {
  const members = [];
  const rowMatches = [...html.matchAll(/<tr[^>]*>([\s\S]*?)<\/tr>/gi)];

  for (const rm of rowMatches) {
    const cellMatches = [...rm[1].matchAll(/<td[^>]*>([\s\S]*?)<\/td>/gi)];
    if (cellMatches.length < 7) continue;

    const cells = cellMatches.map(m => cleanHtml(m[1]));
    const sl = cells[0];
    const maskedRc = cells[1];
    const name = cells[2];
    const fatherHusband = cells[3];
    const mother = cells[4];
    const units = cells[5];
    const issueDate = cells[6];

    if (!/^\d+\.?$/.test(sl)) continue;

    members.push({
      sl: sl.replace(/\.$/, ''),
      maskedRc,
      name,
      fatherHusband,
      mother,
      units: Number(units) || units,
      issueDate
    });
  }
  return members;
}