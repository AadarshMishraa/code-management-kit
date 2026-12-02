const { execFileSync } = require('child_process');
for (const f of ['tests/arch/adr-0001-no-jwt.test.js', 'tests/arch/adr-0002-money.test.js']) {
  execFileSync('node', [f], { stdio: 'inherit' });
}
