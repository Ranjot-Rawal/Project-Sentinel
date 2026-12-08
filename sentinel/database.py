import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from dotenv import load_dotenv
from ibm_cloud_sdk_core.authenticators import IAMAuthenticator
from ibmcloudant.cloudant_v1 import CloudantV1, Document

load_dotenv()


class CloudantStore:
    """Beginner-friendly wrapper around IBM Cloudant for PROJECT SENTINEL."""

    def __init__(self) -> None:
        self.url = (os.getenv("CLOUDANT_URL") or "").strip()
        self.api_key = (os.getenv("CLOUDANT_API_KEY") or "").strip()
        self.db_name = (os.getenv("CLOUDANT_DB_NAME") or "project_sentinel_db").strip()

        if not self.url or not self.api_key:
            raise ValueError("Missing CLOUDANT_URL or CLOUDANT_API_KEY in .env")

        authenticator = IAMAuthenticator(self.api_key)
        self.client = CloudantV1(authenticator=authenticator)
        self.client.set_service_url(self.url)
        self._ensure_database()

    def _ensure_database(self) -> None:
        """Create the Cloudant database if it does not already exist."""
        existing_dbs = self.client.get_all_dbs().get_result()
        if self.db_name not in existing_dbs:
            self.client.put_database(db=self.db_name).get_result()

    def save_document(self, doc_type: str, payload: Dict[str, Any], doc_id: Optional[str] = None) -> str:
        """Save a JSON-compatible document with a type and UTC timestamp."""
        record: Dict[str, Any] = {
            "doc_type": doc_type,
            "updated_at": datetime.now(timezone.utc).isoformat(),
            **payload,
        }
        if doc_id:
            record["_id"] = doc_id
            try:
                current = self.client.get_document(db=self.db_name, doc_id=doc_id).get_result()
                if "_rev" in current:
                    record["_rev"] = current["_rev"]
            except Exception:
                pass

        response = self.client.post_document(db=self.db_name, document=Document.from_dict(record)).get_result()
        return response["id"]

    def list_documents(self, doc_type: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
        """Retrieve documents from Cloudant, optionally filtered by doc_type."""
        result = self.client.post_all_docs(db=self.db_name, include_docs=True, limit=limit).get_result()
        docs: List[Dict[str, Any]] = []
        for row in result.get("rows", []):
            doc = row.get("doc")
            if not doc or str(doc.get("_id", "")).startswith("_design/"):
                continue
            if doc_type and doc.get("doc_type") != doc_type:
                continue
            docs.append(doc)
        return docs
