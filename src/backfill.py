"""Receipt backfill: copies every stored receipt to the job's scratch volume and counts them, as a one-off check after
moving receipts to Blob Storage."""
import json
import logging
import os


def run(storage, scratch):
    names = storage.list_receipts()
    for name in names:
        with open(os.path.join(scratch, name), "w", encoding="utf-8") as out:
            out.write(storage.get_receipt(name.removesuffix(".txt")))
    summary = {"receipts": len(names)}
    logging.info(json.dumps(summary))
    return summary


def main():
    from storage import Storage

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run(Storage(), os.environ.get("SCRATCH_DIR", "/scratch"))


if __name__ == "__main__":
    main()
