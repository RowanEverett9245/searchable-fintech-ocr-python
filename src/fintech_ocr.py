from __future__ import annotations

import json
import os
import time
import uuid
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


BASE_URL = "https://api.infrai.cc/v1"


class InfraiError(RuntimeError):
    """An API envelope reported a business error."""

    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail
        self.status = status


class PaymentDocument:
    def __init__(self, document_id: str, account_id: str, pdf: bytes, amount: float, currency: str):
        self.document_id = document_id
        self.account_id = account_id
        self.pdf = pdf
        self.amount = amount
        self.currency = currency


@dataclass(frozen=True)
class PaymentResult:
    document_id: str
    text: str
    decision: str
    notification: str
    matches: list[dict[str, Any]]


class DocumentClient(Protocol):
    def ocr(self, pdf: bytes) -> str: ...
    def embed(self, text: str) -> list[float]: ...
    def upsert(self, collection: str, vector: list[float], metadata: dict[str, Any]) -> None: ...
    def query(self, collection: str, vector: list[float]) -> list[dict[str, Any]]: ...


class InfraiClient:
    def __init__(self, api_key: str, base_url: str = BASE_URL):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")

    def _request(self, method: str, path: str, body: dict[str, Any]) -> dict[str, Any]:
        payload = json.dumps(body).encode("utf-8")
        request = Request(
            self.base_url + path,
            data=payload,
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            method=method,
        )
        for attempt in range(3):
            try:
                with urlopen(request, timeout=30) as response:
                    status = response.status
                    envelope = json.loads(response.read().decode("utf-8"))
            except HTTPError as error:
                status = error.code
                envelope = json.loads(error.read().decode("utf-8"))
            except URLError as error:
                raise RuntimeError(f"transport error: {error.reason}") from error
            if status == 429 and attempt < 2:
                delay = float(envelope.get("metadata", {}).get("retry_after", 2 ** attempt))
                time.sleep(delay)
                continue
            if not envelope.get("ok"):
                error = envelope.get("error") or {"code": "REQUEST_REJECTED"}
                raise InfraiError(str(error.get("code", "REQUEST_REJECTED")), error, status)
            return envelope
        raise RuntimeError("request attempts exhausted")

    def ocr(self, pdf: bytes) -> str:
        data = self._request("POST", "/v1/pdf/ocr", {"pdf": pdf.decode("latin1")})["data"]
        return str(data.get("text", data))

    def embed(self, text: str) -> list[float]:
        from openai import OpenAI

        client = OpenAI(api_key=self.api_key, base_url=BASE_URL)
        response = client.embeddings.create(input=text, model="text-embedding-3-small")
        return list(response.data[0].embedding)

    def upsert(self, collection: str, vector: list[float], metadata: dict[str, Any]) -> None:
        self._request("POST", "/v1/vector/upsert", {"collection": collection, "vectors": [{"id": metadata["document_id"], "values": vector, "metadata": metadata}]})

    def query(self, collection: str, vector: list[float]) -> list[dict[str, Any]]:
        data = self._request("POST", "/v1/vector/query", {"collection": collection, "embedding": vector, "top_k": 3, "include_metadata": True})["data"]
        return list(data if isinstance(data, list) else data.get("matches", []))


def process_payment_document(document: PaymentDocument, client: DocumentClient, collection: str = "payment-documents") -> PaymentResult:
    text = client.ocr(document.pdf)
    decision = "review" if document.amount >= 10000 else "approved"
    notification = f"Document {document.document_id}: {decision}; audit review required for risk-sensitive payment action."
    vector = client.embed(text)
    metadata = {"document_id": document.document_id, "account_id": document.account_id, "currency": document.currency, "decision": decision, "notification": notification}
    client.upsert(collection, vector, metadata)
    matches = client.query(collection, vector)
    return PaymentResult(document.document_id, text, decision, notification, matches)


def main() -> None:
    api_key = os.environ["INFRAI_API_KEY"]
    with open("sample.pdf", "rb") as source:
        document = PaymentDocument(str(uuid.uuid4()), "acct-demo", source.read(), 42.50, "USD")
    result = process_payment_document(document, InfraiClient(api_key))
    print(json.dumps(result.__dict__, indent=2))


if __name__ == "__main__":
    main()
