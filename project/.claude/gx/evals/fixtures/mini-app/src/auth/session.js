const crypto = require('crypto');

const SECRET = process.env.SESSION_SECRET || 'dev-secret';

function sign(value) {
  return crypto.createHmac('sha256', SECRET).update(value).digest('hex');
}

function createSession(userId) {
  const v = String(userId);
  return 'sid=' + v + '.' + sign(v) + '; HttpOnly; SameSite=Lax; Path=/';
}

function readSession(cookieHeader) {
  const m = /sid=([^.;]+)\.([a-f0-9]+)/.exec(cookieHeader || '');
  if (!m) return null;
  return sign(m[1]) === m[2] ? m[1] : null;
}

module.exports = { createSession, readSession };
