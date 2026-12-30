// Configuration check only. Secret values are never returned.
export default function handler(req, res) {
  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  res.setHeader('Cache-Control', 'no-store');
  if (req.method !== 'GET') {
    res.setHeader('Allow', 'GET');
    res.statusCode = 405;
    return res.end(JSON.stringify({ ok: false, error: 'Method not allowed' }));
  }

  const configured = {
    SMARTPDS_COOKIE: Boolean(String(process.env.SMARTPDS_COOKIE || '').trim()),
    NFSA_COOKIE: Boolean(String(process.env.NFSA_COOKIE || '').trim())
  };

  res.statusCode = 200;
  res.end(JSON.stringify({
    ok: true,
    message: 'Backend चल रहा है। यह केवल Environment Variable की मौजूदगी जाँचता है, SmartPDS login/session की वैधता नहीं।',
    configured
  }));
}
