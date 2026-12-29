"""Explicit, bounded translation and read-aloud for authorized review revisions."""
import logging
from collections import OrderedDict, deque
from collections.abc import Callable
from concurrent.futures import Future, TimeoutError
from dataclasses import dataclass
from hashlib import sha256
from secrets import token_urlsafe
from threading import Lock
from time import monotonic
from typing import Annotated, Literal, TypeVar, cast

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .errors import ApiError, SarvamError
from .explanation_source import MAX_EXPLANATION_CHARS, Source
from .sarvam_client import SarvamGateway

REVIEW_TTL = 1800
CACHE_TTL = 300
Language = Literal["en-IN", "hi-IN", "te-IN"]
Kind = Literal["offers", "bills", "subscriptions"]
Handle = Annotated[str, Field(min_length=20, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]
NO_STORE = {"Cache-Control": "no-store"}
Generated = TypeVar("Generated", str, bytes)
logger = logging.getLogger(__name__)


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: Handle
    operation: Literal["explain", "listen", "clear"]
    language: Language = "en-IN"
    text_id: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = None


async def read_action(request: Request) -> Action:
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise ApiError(415, "invalid_explanation_request", "Use an application/json request.")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 512:
            raise ApiError(413, "invalid_explanation_request", "Explanation request is too large.")
        body.extend(chunk)
    try:
        action = Action.model_validate_json(body)
    except ValidationError:
        raise ApiError(422, "invalid_explanation_request", "Invalid explanation request.") from None
    if request.app.state.settings.production and action.language == "hi-IN" and action.operation != "clear":
        raise ApiError(422, "explanation_language_unavailable", "Explanations and audio are available in English and Telugu.")
    return action


@dataclass(eq=False)
class Revision:
    source: Source
    expires: float
    active: bool = True


def unavailable() -> ApiError:
    return ApiError(404, "explanation_review_unavailable", "This review revision is unavailable.")


def text_id(text: str) -> str:
    return sha256(text.encode()).hexdigest()


class Explanations:
    def __init__(self, gateway: SarvamGateway):
        self.gateway = gateway
        self.lock = Lock()
        self.pairs: OrderedDict[tuple[Kind, str], Revision] = OrderedDict()
        self.cache: OrderedDict[tuple, tuple[float, str | bytes]] = OrderedDict()
        self.pending: dict[tuple, Future] = {}
        self.calls: deque[tuple[float, Revision]] = deque()

    def publish(self, kind: Kind, source: Source, previous: str | None = None) -> str:
        with self.lock:
            if previous:
                old = self.pairs.pop((kind, previous), None)
                if old:
                    self._invalidate(old)
            now = monotonic()
            while self.pairs and next(iter(self.pairs.values())).expires <= now:
                _, expired = self.pairs.popitem(last=False)
                self._invalidate(expired)
            if len(self.pairs) >= 256:
                _, oldest = self.pairs.popitem(last=False)
                self._invalidate(oldest)
            handle = token_urlsafe()
            self.pairs[kind, handle] = Revision(source, now + REVIEW_TTL)
            return handle

    def pair(self, kind: Kind, handle: str) -> Revision:
        with self.lock:
            revision = self.pairs.get((kind, handle))
            if revision is None:
                raise unavailable()
            self._ensure_active(revision)
            return revision

    def clear_pair(self, kind: Kind, handle: str) -> None:
        with self.lock:
            revision = self.pairs.pop((kind, handle), None)
            if revision:
                self._invalidate(revision)

    def invalidate(self, revision: Revision | None) -> None:
        if revision:
            with self.lock:
                self._invalidate(revision)

    def _invalidate(self, revision: Revision) -> None:
        revision.active = False
        for key in list(self.cache):
            if key[0] is revision:
                del self.cache[key]

    @staticmethod
    def _ensure_active(revision: Revision) -> None:
        if not revision.active or revision.expires <= monotonic():
            raise unavailable()

    def _cached(self, key: tuple) -> str | bytes | None:
        entry = self.cache.pop(key, None)
        if entry and entry[0] > monotonic():
            self.cache[key] = entry
            return entry[1]
        return None

    def _paid(self, revision: Revision, key: tuple, generate: Callable[[], Generated]) -> Generated:
        with self.lock:
            self._ensure_active(revision)
            cached = self._cached(key)
            if cached is not None:
                return cast(Generated, cached)
            future = self.pending.get(key)
            if future is None:
                now = monotonic()
                while self.calls and self.calls[0][0] <= now - 60:
                    self.calls.popleft()
                if (len(self.pending) >= 4 or len(self.calls) >= 40
                        or sum(item is revision for _, item in self.calls) >= 8):
                    raise ApiError(429, "explanation_limit", "Please wait before trying again.")
                self.calls.append((now, revision))
                future = self.pending[key] = Future()
                owner = True
            else:
                owner = False
        if not owner:
            try:
                value = future.result(timeout=17)
            except TimeoutError:
                raise SarvamError.timeout() from None
            with self.lock:
                self._ensure_active(revision)
            return cast(Generated, value)
        try:
            value = generate()
            with self.lock:
                self._ensure_active(revision)
                now = monotonic()
                for cached_key, (expires, _) in list(self.cache.items()):
                    if expires <= now:
                        del self.cache[cached_key]
                if len(self.cache) >= 64:
                    self.cache.popitem(last=False)
                self.cache[key] = (min(revision.expires, now + CACHE_TTL), value)
            future.set_result(value)
            return value
        except Exception as exc:
            future.set_exception(exc)
            raise
        finally:
            with self.lock:
                del self.pending[key]

    def explain(self, revision: Revision, language: Language) -> str:
        source = revision.source
        if len(source.template) > MAX_EXPLANATION_CHARS:
            raise SarvamError.invalid_response()
        with self.lock:
            self._ensure_active(revision)
            text = source.local_text(language)
        if text is not None:
            return text
        return self._paid(
            revision, (revision, language, "translation"),
            lambda: self._translate(source, language),
        )

    def _translate(self, source: Source, language: Language) -> str:
        try:
            return source.translated(self.gateway.translate_explanation(source.template, language), language)
        except SarvamError as exc:
            logger.warning(
                "explanation translation failed language=%s status=%d code=%s reason=%s",
                language, exc.status_code, exc.code, (exc.details or {}).get("reason", "upstream"),
            )
            raise

    def listen(self, revision: Revision, language: Language, requested_text: str | None) -> bytes:
        with self.lock:
            self._ensure_active(revision)
            text = revision.source.local_text(language)
            if text is None:
                text = self._cached((revision, language, "translation"))
        if not isinstance(text, str) or text_id(text) != requested_text:
            raise ApiError(409, "explanation_required", "Generate the explanation again before listening.")
        if not 0 < len(text) <= MAX_EXPLANATION_CHARS:
            raise SarvamError.invalid_response()
        return self._paid(revision, (revision, language, "audio", requested_text),
                          lambda: self.gateway.speak_explanation(text, language))


def respond(service: Explanations, revision: Revision, action: Action, response: Response):
    if action.operation == "listen":
        return Response(service.listen(revision, action.language, action.text_id),
                        media_type="audio/mpeg", headers=NO_STORE)
    text = service.explain(revision, action.language)
    response.headers.update(NO_STORE)
    return {"text": text, "text_id": text_id(text)}


router = APIRouter(prefix="/api", tags=["Explanations"])


@router.post("/{kind}/explanation")
def pair_explanation(kind: Literal["offers", "bills"], request: Request, response: Response,
                     action: Annotated[Action, Depends(read_action)]):
    service: Explanations = request.app.state.explanations
    if action.operation == "clear":
        service.clear_pair(kind, action.revision)
        return Response(status_code=204, headers=NO_STORE)
    return respond(service, service.pair(kind, action.revision), action, response)
