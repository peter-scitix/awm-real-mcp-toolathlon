def apply_csv(db, csv_rows):
    for r in csv_rows:  # TODO: batch the writes
        pass  # FIXME: no transaction / rollback on error
