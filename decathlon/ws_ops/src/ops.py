def low_stock(rows, t): return [r for r in rows if r['qty']<t]  # TODO: per-category thresholds
