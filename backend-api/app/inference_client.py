"""HTTP client for the AI Inference Service."""

from __future__ import annotations

import logging
import time

import httpx
from fastapi import HTTPException

from .config import Settings

log = logging.getLogger("backend.inference")


class InferenceClient:
    def __init__(self, s: Settings):
        self.s = s
        headers = {}
        if s.inference_api_key:
            headers["X-API-Key"] = s.inference_api_key
        if s.inference_hf_token:  # private Hugging Face Space
            headers["Authorization"] = f"Bearer {s.inference_hf_token}"
        self.client = httpx.AsyncClient(base_url=s.inference_url.rstrip("/"), headers=headers, timeout=s.inference_timeout_s)
        self._info: dict | None = None
        self._info_at = 0.0

    async def close(self):
        await self.client.aclose()

    async def health(self) -> dict:
        try:
            r = await self.client.get("/health", timeout=10)
            return r.json()
        except Exception as exc:  # noqa: BLE001
            return {"status": "unreachable", "model_loaded": False, "error": str(exc)}

    async def model_info(self, max_age_s: float = 300) -> dict | None:
        if self._info and time.monotonic() - self._info_at < max_age_s:
            return self._info
        try:
            r = await self.client.get("/model-info", timeout=15)
            r.raise_for_status()
            self._info, self._info_at = r.json(), time.monotonic()
        except Exception as exc:  # noqa: BLE001
            log.warning("model-info failed: %s", exc)
        return self._info

    async def predict(self, jpeg: bytes) -> dict:
        """Full analysis. The result's "status" is OK, REJECTED_QUALITY or REJECTED_NOT_SKIN."""
        return await self._post_image("/predict", jpeg, params={"gradcam": "true"})

    async def quality(self, jpeg: bytes) -> dict:
        """Quality gate only (fast). Uses the thresholds calibrated in the notebook."""
        return await self._post_image("/quality", jpeg)

    async def _post_image(self, path: str, jpeg: bytes, params: dict | None = None) -> dict:
        last_exc: Exception | None = None
        for attempt in (1, 2):  # one retry covers a sleeping free-tier server waking up
            try:
                r = await self.client.post(path, params=params or {},
                                           files={"image": ("scan.jpg", jpeg, "image/jpeg")})
            except httpx.HTTPError as exc:
                last_exc = exc
                log.warning("Inference %s attempt %s failed: %s", path, attempt, exc)
                continue
            if r.status_code == 200:
                return r.json()
            if r.status_code in (400, 413):
                raise HTTPException(status_code=400, detail=r.json().get("detail", "Image rejected by the model"))
            if r.status_code == 401:
                log.error("Inference service rejected our API key")
                raise HTTPException(status_code=502, detail="Server configuration error (inference key).")
            last_exc = RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
            log.warning("Inference %s attempt %s failed: %s", path, attempt, last_exc)
        raise HTTPException(
            status_code=503,
            detail="The AI service is not available right now. Please try again in a minute.",
        ) from last_exc
