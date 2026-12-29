import crypto from 'node:crypto';
// Only the last 4 digits are ever shown or stored.
export function maskRc(v){const s=String(v??'').trim();return s?'XXXXXXXX'+s.slice(-4):'';}
// Secret-keyed fingerprint: tells rows apart in the sheet without keeping the number.
export function rowKey(v){return crypto.createHmac('sha256',process.env.SESSION_SECRET||'').update(String(v??'')).digest('hex').slice(0,16);}
export function schemeCode(v){const s=String(v??'');return /aay|antyodaya|अन्त/i.test(s)?'AAY':/phh|priority|पात्र/i.test(s)?'PHH':'';}
