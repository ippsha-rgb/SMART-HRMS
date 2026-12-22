from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Optional

import httpx

from app.core.config import settings
from app.core.security import decrypt_secret
from app.models.company import Company


class CompreFaceError(Exception):
    """Base error raised when Exadel CompreFace integration fails."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass
class CompreFaceEnrollResult:
    subject: str
    image_id: Optional[str]
    raw_response: dict[str, Any]


@dataclass
class CompreFaceRecognitionResult:
    matched: bool
    subject: Optional[str]
    similarity: float
    liveness_passed: Optional[bool]
    face_count: int
    box: Optional[dict[str, Any]]
    message: str


def build_subject_id(company_id: int, employee_code: str) -> str:
    """Create a globally unique, company-isolated CompreFace subject identifier."""
    safe_code = re.sub(r"[^A-Za-z0-9_-]", "_", employee_code.strip())
    return f"cmp_{company_id}_emp_{safe_code}"


class CompreFaceClient:
    """
    Real Exadel CompreFace REST API client with strict company-level isolation.

    Each company is configured with its own CompreFace Recognition Service API key
    (representing an isolated face collection in CompreFace) and every subject ID
    is additionally namespaced with `cmp_{company_id}_emp_{employee_code}`.

    No recognition result is ever simulated or faked. If the CompreFace server is
    unreachable or unconfigured, a CompreFaceError is raised so callers can fail
    safely and offer manual attendance fallback.
    """

    def __init__(
        self,
        base_url: Optional[str],
        api_key: Optional[str],
        *,
        similarity_threshold: float = 0.80,
        det_prob_threshold: float = 0.80,
        timeout_seconds: Optional[int] = None,
        face_plugins: Optional[str] = None,
    ) -> None:
        self.base_url = (base_url or settings.COMPREFACE_BASE_URL).rstrip("/")
        self.api_key = (api_key or "").strip()
        self.similarity_threshold = similarity_threshold
        self.det_prob_threshold = det_prob_threshold
        self.timeout_seconds = timeout_seconds or settings.COMPREFACE_TIMEOUT_SECONDS
        self.face_plugins = (
            face_plugins if face_plugins is not None else settings.COMPREFACE_FACE_PLUGINS
        )

    @classmethod
    def for_company(cls, company: Company) -> "CompreFaceClient":
        api_key = decrypt_secret(company.compreface_api_key_encrypted)
        if not api_key:
            raise CompreFaceError(
                "CompreFace Recognition Service API key is not configured for this company. "
                "Please ask your Admin to configure it under Settings.",
                status_code=503,
            )
        return cls(
            base_url=company.compreface_base_url or settings.COMPREFACE_BASE_URL,
            api_key=api_key,
            similarity_threshold=float(company.face_similarity_threshold),
            det_prob_threshold=settings.COMPREFACE_DET_PROB_THRESHOLD,
        )

    def _headers(self) -> dict[str, str]:
        return {"x-api-key": self.api_key}

    def check_health(self) -> dict[str, Any]:
        url = f"{self.base_url}/api/v1/recognition/subjects"
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.get(url, headers=self._headers())
        except httpx.RequestError as exc:
            raise CompreFaceError(
                f"Unable to reach CompreFace API at {self.base_url}: {exc}", status_code=503
            )

        if resp.status_code in (401, 403):
            raise CompreFaceError(
                "Invalid CompreFace API key for this company workspace.", status_code=502
            )
        if resp.status_code >= 400:
            raise CompreFaceError(
                f"CompreFace returned HTTP {resp.status_code}: {resp.text[:200]}",
                status_code=502,
            )
        data = resp.json() if resp.content else {}
        return {
            "status": "connected",
            "base_url": self.base_url,
            "subject_count": len(data.get("subjects", [])) if isinstance(data, dict) else 0,
        }

    def register_face(
        self, subject: str, image_bytes: bytes, filename: str = "face.jpg", content_type: str = "image/jpeg"
    ) -> CompreFaceEnrollResult:
        """Upload a live-captured image directly in memory to CompreFace."""
        url = f"{self.base_url}/api/v1/recognition/faces"
        params = {
            "subject": subject,
            "det_prob_threshold": str(self.det_prob_threshold),
        }
        files = {"file": (filename, image_bytes, content_type)}
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.post(url, params=params, headers=self._headers(), files=files)
        except httpx.RequestError as exc:
            raise CompreFaceError(
                f"Face recognition service is currently unavailable ({exc}). Please try again later.",
                status_code=503,
            )

        if resp.status_code in (401, 403):
            raise CompreFaceError("CompreFace API authentication failed.", status_code=502)
        if resp.status_code == 400:
            detail = self._extract_error(resp, "No valid face detected in the captured image.")
            raise CompreFaceError(detail, status_code=400)
        if resp.status_code >= 400:
            detail = self._extract_error(resp, f"CompreFace enrollment failed (HTTP {resp.status_code}).")
            raise CompreFaceError(detail, status_code=502)

        data = resp.json()
        return CompreFaceEnrollResult(
            subject=data.get("subject", subject),
            image_id=data.get("image_id"),
            raw_response=data,
        )

    def recognize_face(
        self,
        image_bytes: bytes,
        filename: str = "capture.jpg",
        content_type: str = "image/jpeg",
        require_liveness: bool = False,
    ) -> CompreFaceRecognitionResult:
        """Verify a live face capture against this company's isolated CompreFace collection."""
        url = f"{self.base_url}/api/v1/recognition/recognize"
        params: dict[str, str] = {
            "limit": "1",
            "prediction_count": "1",
            "det_prob_threshold": str(self.det_prob_threshold),
        }
        if self.face_plugins:
            params["face_plugins"] = self.face_plugins

        files = {"file": (filename, image_bytes, content_type)}
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.post(url, params=params, headers=self._headers(), files=files)
        except httpx.RequestError as exc:
            raise CompreFaceError(
                f"Face recognition service is currently unavailable ({exc}). "
                "You may submit a manual attendance fallback request.",
                status_code=503,
            )

        if resp.status_code in (401, 403):
            raise CompreFaceError("CompreFace API authentication failed.", status_code=502)
        if resp.status_code == 400:
            detail = self._extract_error(resp, "No face detected in the submitted image.")
            return CompreFaceRecognitionResult(
                matched=False,
                subject=None,
                similarity=0.0,
                liveness_passed=None,
                face_count=0,
                box=None,
                message=detail,
            )
        if resp.status_code >= 400:
            detail = self._extract_error(
                resp, f"CompreFace verification failed (HTTP {resp.status_code})."
            )
            raise CompreFaceError(detail, status_code=502)

        payload = resp.json()
        results = payload.get("result") or []
        if not results:
            return CompreFaceRecognitionResult(
                matched=False,
                subject=None,
                similarity=0.0,
                liveness_passed=None,
                face_count=0,
                box=None,
                message="No face detected. Ensure good lighting and look directly at the camera.",
            )

        if len(results) > 1:
            return CompreFaceRecognitionResult(
                matched=False,
                subject=None,
                similarity=0.0,
                liveness_passed=None,
                face_count=len(results),
                box=None,
                message="Multiple faces detected. Please ensure only one person is in front of the camera.",
            )

        face = results[0]
        box = face.get("box")
        subjects = face.get("subjects") or []
        if not subjects:
            return CompreFaceRecognitionResult(
                matched=False,
                subject=None,
                similarity=0.0,
                liveness_passed=None,
                face_count=1,
                box=box,
                message="Face not recognized. Please ensure your face is enrolled.",
            )

        # Evaluate liveness / anti-spoofing plugin if returned by CompreFace server
        liveness_passed: Optional[bool] = None
        if "liveness" in face and isinstance(face["liveness"], dict):
            liveness_val = str(face["liveness"].get("value", "")).lower()
            liveness_passed = liveness_val in ("real", "live", "true", "1")
        elif require_liveness:
            # Strict mode: company required liveness check, plugin not active in CompreFace
            return CompreFaceRecognitionResult(
                matched=False,
                subject=None,
                similarity=0.0,
                liveness_passed=False,
                face_count=1,
                box=box,
                message="Liveness verification required by company policy, but liveness plugin returned no signal.",
            )

        if liveness_passed is False:
            return CompreFaceRecognitionResult(
                matched=False,
                subject=None,
                similarity=0.0,
                liveness_passed=False,
                face_count=1,
                box=box,
                message="Liveness check failed (possible spoof attempt).",
            )

        best = subjects[0]
        best_subject = best.get("subject")
        best_similarity = float(best.get("similarity", 0.0))

        if best_similarity < self.similarity_threshold:
            return CompreFaceRecognitionResult(
                matched=False,
                subject=best_subject,
                similarity=best_similarity,
                liveness_passed=liveness_passed,
                face_count=1,
                box=box,
                message=(
                    f"Face match confidence ({best_similarity:.2%}) is below the required "
                    f"threshold ({self.similarity_threshold:.2%})."
                ),
            )

        return CompreFaceRecognitionResult(
            matched=True,
            subject=best_subject,
            similarity=best_similarity,
            liveness_passed=liveness_passed,
            face_count=1,
            box=box,
            message="Identity verified successfully.",
        )

    def delete_subject(self, subject: str) -> dict[str, Any]:
        """Revoke/delete all registered biometric embeddings for a subject in CompreFace."""
        url = f"{self.base_url}/api/v1/recognition/faces"
        params = {"subject": subject}
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.delete(url, params=params, headers=self._headers())
        except httpx.RequestError as exc:
            raise CompreFaceError(
                f"Unable to reach CompreFace API to delete biometric data: {exc}",
                status_code=503,
            )

        if resp.status_code in (200, 204, 404):
            return {"deleted": True, "subject": subject}
        raise CompreFaceError(
            self._extract_error(resp, f"Failed to remove biometric profile (HTTP {resp.status_code})."),
            status_code=502,
        )

    @staticmethod
    def _extract_error(resp: httpx.Response, fallback: str) -> str:
        try:
            data = resp.json()
            if isinstance(data, dict) and data.get("message"):
                return str(data["message"])
        except Exception:
            pass
        return fallback
