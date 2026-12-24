"""The review app. Spec: specs/review.md"""

from collections.abc import Callable

from fastapi import FastAPI

from medbot.config import Settings
from medbot.extraction import ExtractionResult

Extractor = Callable[[bytes, str], ExtractionResult]


def create_app(settings: Settings, extractor: Extractor | None = None) -> FastAPI:
    raise NotImplementedError
