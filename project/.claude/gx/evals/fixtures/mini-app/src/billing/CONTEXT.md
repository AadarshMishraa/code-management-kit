# billing

Purpose: build and render invoices.

Public API: createInvoice, renderInvoice, legacyTotal

Invariants:
- Every amount is an integer number of paise (ADR-0002).

May import: auth, util.

Do not:
- Use floats, toFixed or parseFloat for money. Format with formatCurrency from src/util.

ADRs: ADR-0002, ADR-0003
