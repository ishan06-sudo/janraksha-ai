"""Run one authorized Gemini request using only fictional text."""
import asyncio

from backend.app.config import Settings
from backend.app.gemini import ExtractionUnavailable, Gemini
from backend.app.models import Submission


async def main() -> None:
    cfg = Settings.from_env()
    if not cfg.gemini_key:
        raise SystemExit("Set GEMINI_API_KEY privately in .env or Secret Manager before running this check.")
    client = Gemini(cfg.gemini_key, cfg.model)
    try:
        result = await client.extract(Submission(
            text="Fictional exercise: floodwater covers the road near Daya Nagar in Odisha. "
                 "Two people are reported stranded next to the bridge.",
            consent=True, location="Daya Nagar, Odisha (fictional)",
        ), None, None)
        print(f"Gemini {client.model} returned schema {result.schema_version}; "
              f"category={result.incident_category}; claims={len(result.extracted_claims)}")
    except ExtractionUnavailable:
        raise SystemExit("Gemini did not return a usable extraction. Check model access, quota and connectivity.") from None
    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())
