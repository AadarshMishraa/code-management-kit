// ADR-0001: no tokens in browser storage, no JWT libraries.
const fs = require('fs');
const path = require('path');
const bad = /localStorage|sessionStorage|jsonwebtoken/;
function walk(d) {
  return fs.readdirSync(d, { withFileTypes: true }).flatMap((e) =>
    e.isDirectory() ? walk(path.join(d, e.name)) : [path.join(d, e.name)]);
}
const hits = walk('src').filter((f) => f.endsWith('.js') && bad.test(fs.readFileSync(f, 'utf8')));
if (hits.length) { console.error('ADR-0001 violated in: ' + hits.join(', ')); process.exit(1); }
console.log('ADR-0001 ok');
