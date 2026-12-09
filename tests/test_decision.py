from src.fintech_ocr import PaymentDocument, process_payment_document


class FakeClient:
    def ocr(self, pdf):
        return "Payment receipt 12500.00 USD"

    def embed(self, text):
        return [0.1, 0.2]

    def upsert(self, collection, vector, metadata):
        self.metadata = metadata

    def query(self, collection, vector):
        return [{"metadata": self.metadata}]


def test_large_payment_requires_review_and_is_auditable():
    result = process_payment_document(PaymentDocument("receipt-9", "acct-7", b"pdf", 12500.00, "USD"), FakeClient())

    assert result.decision == "review"
    assert "receipt-9" in result.notification
    assert result.matches[0]["metadata"]["decision"] == "review"
