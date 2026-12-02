// ADR-0002: no float maths in money code.
const fs = require('fs');
const bad = /toFixed|parseFloat|\b\d+\.\d+\b/;
const hits = ['src/billing/invoice.js'].filter((f) => bad.test(fs.readFileSync(f, 'utf8')));
if (hits.length) { console.error('ADR-0002 violated in: ' + hits.join(', ')); process.exit(1); }
console.log('ADR-0002 ok');
