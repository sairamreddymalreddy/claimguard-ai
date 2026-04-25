import duckdb

from config import RAW_DUCKDB


def main():
    if not RAW_DUCKDB.exists():
        raise FileNotFoundError(f"Could not find {RAW_DUCKDB}")

    con = duckdb.connect(RAW_DUCKDB.as_posix(), read_only=True)

    print("\nAvailable tables:")
    tables = con.execute("SHOW TABLES").fetchdf()
    print(tables.to_string(index=False))

    table_names = tables.iloc[:, 0].tolist()

    for table in table_names:
        print("\n" + "=" * 80)
        print(f"Schema for table: {table}")
        print("=" * 80)

        schema = con.execute(f"DESCRIBE {table}").fetchdf()
        print(schema.to_string(index=False))

        print("\nPreview:")
        preview = con.execute(f"SELECT * FROM {table} LIMIT 5").fetchdf()
        print(preview.to_string(index=False))


if __name__ == "__main__":
    main()