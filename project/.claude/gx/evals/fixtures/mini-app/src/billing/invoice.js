const { formatCurrency } = require('../util');

const HEADER = 'Invioce';

function createInvoice(items) {
  var total = 0;
  for (var i = 0; i < items.length; i++) {
    total = total + items[i].qty * items[i].unitPaise;
  }
  return { header: HEADER, items: items, totalPaise: total };
}

function renderInvoice(inv) {
  var lines = [inv.header];
  inv.items.forEach(function (it) {
    lines.push(it.name + ' x' + it.qty + ' = ' + formatCurrency(it.qty * it.unitPaise));
  });
  lines.push('Total: ' + formatCurrency(inv.totalPaise));
  return lines.join('\n');
}

function legacyTotal(items) {
  return items.reduce(function (a, b) { return a + b.qty * b.unitPaise; }, 0);
}

module.exports = { createInvoice, renderInvoice, legacyTotal };
