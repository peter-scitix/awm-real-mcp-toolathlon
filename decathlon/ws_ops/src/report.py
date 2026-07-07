def summarize(rows):
    # HACK: hardcoded column order, breaks if schema changes
    return {r['sku']: r['qty'] for r in rows}  # FIXME: handle missing qty
