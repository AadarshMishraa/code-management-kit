// Formats integer paise as an INR string: 123450 -> "₹1,234.50".
function formatCurrency(paise) {
  const sign = paise < 0 ? '-' : '';
  const abs = Math.abs(paise);
  const rupees = Math.trunc(abs / 100);
  const rem = abs % 100;
  return sign + '₹' + rupees.toLocaleString('en-IN') + '.' + String(rem).padStart(2, '0');
}

module.exports = { formatCurrency };
