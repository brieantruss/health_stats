import csv
import glob
import os
import sys

import mysql.connector


DB_CONFIG = {
    "host": "localhost",
    "user": "modulo",
    "password": "modulo",
    "database": "health_stats",
}


def load_oxygen_data(processed_dir):
    if not os.path.isdir(processed_dir):
        raise FileNotFoundError(f"Processed oxygen directory not found: {processed_dir}")

    files = sorted(glob.glob(os.path.join(processed_dir, "*.csv")))
    if not files:
        print(f"No CSV files found in {processed_dir}.")
        return

    connection = mysql.connector.connect(**DB_CONFIG)
    cursor = connection.cursor()
    try:
        cursor.execute("SELECT `Date`, `Time`, o2_saturation FROM oxygen")
        existing = {
            (date, time, float(value))
            for date, time, value in cursor.fetchall()
        }
        insert_query = """
            INSERT INTO oxygen (`Date`, `Time`, o2_saturation, last_updated)
            VALUES (%s, %s, %s, %s)
        """
        inserted = 0
        for file_path in files:
            rows = []
            with open(file_path, newline="", encoding="utf-8-sig") as csv_file:
                reader = csv.DictReader(csv_file)
                required = {"Date", "Time", "Oxygen saturation", "last_updated"}
                if not required.issubset(reader.fieldnames or []):
                    raise ValueError(
                        f"Unexpected oxygen CSV columns in {os.path.basename(file_path)}"
                    )

                for row in reader:
                    try:
                        value = float(row["Oxygen saturation"])
                        key = (row["Date"], row["Time"], value)
                        if key not in existing:
                            rows.append((*key, row["last_updated"]))
                            existing.add(key)
                    except (TypeError, ValueError) as error:
                        raise ValueError(
                            f"Invalid oxygen record in {os.path.basename(file_path)}"
                        ) from error

            if rows:
                cursor.executemany(insert_query, rows)
                connection.commit()
                count = cursor.rowcount
                inserted += count
                print(
                    f"{count} records inserted successfully from "
                    f"{os.path.basename(file_path)} into oxygen"
                )

        print(f"Loaded {inserted} new oxygen records.")
    finally:
        cursor.close()
        connection.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python3 load_oxygen.py <processed_directory>")
    load_oxygen_data(sys.argv[1])
