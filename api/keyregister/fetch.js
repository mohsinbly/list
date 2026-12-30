// api/keyregister/fetch.js
// POST body: { fpsId, month, year, distCode, afsoCode }
// Response: { ok, header, records[] }

import { fetchKeyRegister } from '../../lib/smartpds.js';

export default async function handler(req, res) {
  if (req.method !== 'POST') {
    res.setHeader('Allow', 'POST');
    return send(res, 405, { ok: false, error: 'Method not allowed' });
  }
  try {
    const p = await readBody(req);
    const fpsId = String(p.fpsId || '').trim();
    const month = String(p.month || '').trim();
    const year = String(p.year || '').trim();
    const distCode = String(p.distCode || '').trim();
    const afsoCode = String(p.afsoCode || '').trim();

    if (!fpsId || !month || !year || !distCode || !afsoCode) {
      return send(res, 400, { ok: false, error: 'fpsId, month, year, distCode, afsoCode आवश्यक हैं।' });
    }

    const { header, records } = await fetchKeyRegister({ fpsId, month, year, distCode, afsoCode });
    return send(res, 200, { ok: true, header, count: records.length, records });
  } catch (e) {
    return send(res, 502, { ok: false, error: e.message || 'Key Register नहीं मिला।' });
  }
}

function send(res, status, obj) {
  res.statusCode = status;
  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  res.setHeader('Cache-Control', 'no-store');
  res.end(JSON.stringify(obj));
}
async function readBody(req) {
  if (req.body && typeof req.body === 'object') return req.body;
  let s = '';
  for await (const c of req) s += c;
  try { return JSON.parse(s || '{}'); } catch { return {}; }
}