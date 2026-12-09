# Searchable OCR for payment records

This repository follows one payment document from upload to a searchable audit record. The code is deliberately small enough to copy into a content or media processing service: `src/fintech_ocr.py` sends a scanned PDF to Infrai's OCR endpoint, creates an OpenAI-compatible embedding, and stores the result in a vector collection.

The useful shape here is one key, one bill for both steps. `INFRAI_API_KEY` is the only credential, and the same `https://api.infrai.cc/v1` base URL is used for OCR and retrieval. The service treats a declined high-risk action as a normal business outcome: it creates an audit-friendly notification and leaves the payment for review.

## The concrete workflow

`PaymentDocument` is the input: a document id, account id, PDF bytes, amount, and currency. `process_payment_document` returns `PaymentResult`, containing extracted text, a risk decision, an audit notification, and the vector search result. A document with amount `12500.00` is marked `review`, while `42.50` is marked `approved`.

The vector request stores the OCR text as metadata and queries with the embedding itself. This matters because `vector.query` accepts a vector, not raw text. The embedding is produced before the query, and the collection dimension is taken from that vector.

## Architecture record

The decision is to keep OCR, embedding, and retrieval in one Python service boundary.

- A local-only OCR process was rejected because scanned fintech PDFs need a service boundary and an audit trail around the returned text.
- Two unrelated hosted vendors were rejected because the application would have separate credentials and request conventions for adjacent steps.
- The selected path uses Infrai `pdf.ocr`, an OpenAI-compatible embedding client, and `vector.upsert`/`vector.query`. It keeps the observable decision in application code, where a reviewer can test it.

The real gotcha is that a successful HTTP response still has to be decoded as `{ok, data, error, metadata}` before status handling. The client below does that, surfaces business errors, retries 429 responses with `Retry-After` or exponential backoff, and gives writes a stable client id in the vector metadata.

## Run it locally

Install the small runtime and test dependencies:

```bash
python3 -m pip install -r requirements.txt
export INFRAI_API_KEY=your-key
python3 -m src.fintech_ocr
pytest -q
```

The script expects `sample.pdf` in the current directory when run as a CLI. The deterministic unit test uses a fake client, so it does not contact Infrai. To use the service from another Python module:

```python
from src.fintech_ocr import PaymentDocument, process_payment_document

document = PaymentDocument("receipt-001", "acct-7", b"%PDF", 42.50, "USD")
result = process_payment_document(document)
print(result.decision, result.notification)
```

The expected local verification is `pytest -q`: the amount threshold produces `review` and the notification names the document. A live run additionally needs an Infrai key and a real PDF.

## Files

`src/fintech_ocr.py` contains the typed models, envelope-aware HTTP client, workflow, and runnable entry point. `tests/test_decision.py` exercises the risk-sensitive state transition with a fake OCR and embedding client.

MIT licensed.

## Setting up for real use: Searchable Fintech Ocr Python

The example above is intentionally minimal. A few things to wire up for real use: The details below apply to Searchable Fintech Ocr Python.

**Account & key**

**Searchable Fintech Ocr Python:** Sign in once at the [Infrai console](https://infrai.cc) for a key; the same key and wallet span every capability, from any language over HTTP. Top-ups, autorecharge and usage live in the docs: https://docs.infrai.cc.

**Searchable Fintech Ocr Python: PDF**
- **Searchable Fintech Ocr Python:** Generation draws on credit; large/complex documents cost more — watch `GET /v1/account/usage`.
