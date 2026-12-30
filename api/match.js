// api/match.js
// POST body: { fpsId, month, year, distCode, afsoCode, nfsaParams: {distCode, fpsCode, blockCode, category, rcNo} }
// दोनों स्रोतों से डेटा लाकर मैचिंग करता है और unmasked सूची लौटाता है

import { buildUrl, fetchNfsaPage } from '../lib/nfsa.js';
import { parseMemberTable } from '../lib/parser.js';
import { fetchKeyRegister } from '../lib/smartpds.js';
import { matchRecords, summarize } from '../lib/matcher.js';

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
    const nfsaParams = p.nfsaParams || {};

    if (!fpsId || !month || !year || !distCode || !afsoCode) {
      return send(res, 400, { ok: false, error: 'fpsId, month, year, distCode, afsoCode आवश्यक हैं।' });
    }
    if (!nfsaParams.distCode || !nfsaParams.fpsCode || !nfsaParams.blockCode || !nfsaParams.rcNo) {
      return send(res, 400, { ok: false, error: 'nfsaParams में distCode, fpsCode, blockCode, rcNo आवश्यक हैं।' });
    }

    // 1) SmartPDS Key Register
    let kr;
    try {
      kr = await fetchKeyRegister({ fpsId, month, year, distCode, afsoCode });
    } catch (e) {
      return send(res, 502, { ok: false, error: 'Key Register असफल: ' + e.message });
    }

    // 2) NFSA सदस्य सूची
    let members;
    try {
      const url = buildUrl(nfsaParams);
      const { response, html } = await fetchNfsaPage(url);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      members = parseMemberTable(html);
    } catch (e) {
      return send(res, 502, { ok: false, error: 'NFSA सदस्य सूची असफल: ' + e.message });
    }

    // 3) मैचिंग
    const results = matchRecords(members, kr.records);
    const summary = summarize(results);

    return send(res, 200, {
      ok: true,
      keyRegisterHeader: kr.header,
      keyRegisterCount: kr.records.length,
      nfsaMemberCount: members.length,
      summary,
      results
    });
  } catch (e) {
    return send(res, 502, { ok: false, error: e.message || 'मैचिंग असफल।' });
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