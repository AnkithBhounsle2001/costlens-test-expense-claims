"""Receipts, reports and the receipt job queue in Azure Storage, reached with the account's connection string."""
import json
import logging
import os

RECEIPTS, REPORTS, QUEUE = "receipts", "reports", "receipt-jobs"

# The Azure SDK logs every HTTP request and response at INFO. Keep only its warnings, so the logs stay small.
logging.getLogger("azure").setLevel(logging.WARNING)


class Storage:
    def __init__(self, connection_string=None):
        from azure.storage.blob import BlobServiceClient
        from azure.storage.queue import QueueClient

        connection_string = connection_string or os.environ["STORAGE_CONNECTION_STRING"]
        self.blobs = BlobServiceClient.from_connection_string(connection_string)
        self.queue = QueueClient.from_connection_string(connection_string, QUEUE)

    def put_receipt(self, claim_id, text):
        self.blobs.get_blob_client(RECEIPTS, f"{claim_id}.txt").upload_blob(text.encode(), overwrite=True)

    def get_receipt(self, claim_id):
        return self.blobs.get_blob_client(RECEIPTS, f"{claim_id}.txt").download_blob().readall().decode()

    def list_receipts(self):
        return [blob.name for blob in self.blobs.get_container_client(RECEIPTS).list_blobs()]

    def put_report(self, name, text):
        self.blobs.get_blob_client(REPORTS, name).upload_blob(text.encode(), overwrite=True)

    def enqueue(self, claim_id):
        self.queue.send_message(json.dumps({"claim_id": claim_id}))

    def receive(self, count=16, visibility_seconds=60):
        """Up to `count` jobs as (claim_id, message). A job not deleted comes back after `visibility_seconds`."""
        return [(json.loads(m.content)["claim_id"], m)
                for m in self.queue.receive_messages(messages_per_page=count, visibility_timeout=visibility_seconds,
                                                     max_messages=count)]

    def done(self, message):
        self.queue.delete_message(message)
