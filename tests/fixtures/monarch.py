def monarch_csv(*rows: str) -> str:
    """A Monarch export: the header, then each row as a line ending in a newline."""
    header = "Date,Merchant,Category,Account,Original Statement,Notes,Amount,Tags\n"
    return header + "".join(rows)
