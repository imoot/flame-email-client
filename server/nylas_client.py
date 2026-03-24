import nylas
import os
from dotenv import load_dotenv

load_dotenv(override=True)

client = nylas.Client(api_key=os.getenv("NYLAS_API_KEY"))


def download_attachment(attachment_id: str, message_id: str, grant_id: str) -> bytes:
    attachment_data = client.attachments.download_bytes(
        grant_id,
        attachment_id,
        query_params={"message_id": message_id},
    )
    return attachment_data
