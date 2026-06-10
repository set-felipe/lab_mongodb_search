from app.collectors.pncp_search_client import PNCPSearchClient
from app.normalizers.pncp_search_normalizer import normalize_search_payload
from app.storage.raw_capture_store import RawCaptureStore

with PNCPSearchClient() as client:
    payload = client.fetch_page(page=1, page_size=10)

store = RawCaptureStore()
metadata = store.save_json(
    payload=payload,
    source="pncp_search",
    page=1,
)

editais = normalize_search_payload(
    payload,
    captured_at=metadata.captured_at,
    raw_hash=metadata.raw_hash,
    raw_file_path=str(metadata.raw_file_path),
)

print(f"Quantidade normalizada: {len(editais)}")
print(editais[0])