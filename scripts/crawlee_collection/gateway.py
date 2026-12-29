"""Parse the approved PriceAI model catalog and CardNav gateway detail pages."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urlsplit

from scripts.collection.collection_lib.pipeline import SourceCapture


CARDNAV_ORIGIN = "https://cardnav.xyz"
_DETAIL_PATH = re.compile(r"^/llm-gateway/([a-z0-9][a-z0-9-]{0,120})$")
_SPACE = re.compile(r"\s+")
_PRICE = re.compile(r"[$¥￥]?\s*((?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?)\s*[xX×倍]?")
_VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
_LIST_ACTIONS = {"详情", "了解详情", "访问", "访问 ↗", "访问↗", "↗", "打开", "参与赞赏"}
_PRICE_FIELDS = ("input_price", "output_price", "cache_input_price", "cache_output_price")
_MODEL_LABEL_RE = re.compile(
    r"^(?P<label>.+?)\s+(?:ChatGPT|Claude|Gemini|Grok|GLM|DeepSeek|Kimi|千问|图片生成|视频生成)(?:\s*·.*)?$",
    re.IGNORECASE,
)


def normalize_gateway_model_id(value: str) -> str:
    """Return the project-standard lowercase model id, e.g. GPT 5.6 Luna."""
    return _SPACE.sub("-", " ".join(value.strip().split()).casefold())


def is_allowed_cardnav_detail_url(url: str) -> bool:
    return url.startswith(CARDNAV_ORIGIN) and _DETAIL_PATH.fullmatch(url[len(CARDNAV_ORIGIN):]) is not None


@dataclass(frozen=True)
class GatewayListing:
    slug: str
    detail_url: str
    host: str
    name: str
    summary: str
    score: float | None = None


class _MarkupParser(HTMLParser):
    def __init__(self, *, listings: bool = False) -> None:
        super().__init__(convert_charrefs=True)
        self._listings = listings
        self._info_cell = False
        self._header_cell = False
        self._ignored: list[str] = []
        self._paragraph: list[str] | None = None
        self.rows: list[dict[str, object]] = []
        self._row: dict[str, object] | None = None
        self._cell: list[str] | None = None
        self._anchor: dict[str, object] | None = None
        self._heading: list[str] | None = None
        self.heading = ""
        self.description = ""
        self.text: list[str] = []

    def _is_cell_noise(self, tag: str, values: dict[str, str]) -> bool:
        if tag == "button" and (
            self._info_cell or self._header_cell
            or any(key in values for key in ("popovertarget", "aria-haspopup", "aria-expanded"))
        ):
            return True
        return (
            "popover" in values
            or values.get("role", "").casefold() in {"dialog", "tooltip"}
            or values.get("aria-hidden", "").casefold() == "true"
            or any(cls == "mobile-row-sequence" or cls.startswith("merchant-badge")
                   for cls in values.get("class", "").split())
        )

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key: value or "" for key, value in attrs}
        if self._ignored or (self._cell is not None and self._is_cell_noise(tag, values)):
            # Track every nested element so an inner closing tag cannot end the ignored subtree.
            if tag not in _VOID_TAGS:
                self._ignored.append(tag)
            return
        if self._info_cell and tag == "p":
            self._paragraph = []
        if tag == "tr":
            self._row = {"cells": [], "anchors": []}
        elif tag in {"td", "th"} and self._row is not None:
            self._cell = []
            cells = self._row["cells"]
            assert isinstance(cells, list)
            self._header_cell = tag == "th"
            self._info_cell = self._listings and len(cells) == 1
            if self._info_cell:
                self._row["info_parts"] = self._cell
        elif tag == "a" and self._row is not None:
            self._anchor = {"href": values.get("href", ""), "text": []}
            anchors = self._row["anchors"]
            assert isinstance(anchors, list)
            anchors.append(self._anchor)
        elif tag == "h1":
            self._heading = []
        elif tag == "meta" and values.get("name", "").casefold() == "description":
            self.description = _clean(values.get("content", ""))

    def handle_endtag(self, tag: str) -> None:
        if self._ignored:
            if tag == self._ignored[-1]:
                self._ignored.pop()
            return
        if tag == "p" and self._paragraph is not None and self._row is not None:
            if not self._row.get("summary"):
                self._row["summary"] = _clean("".join(self._paragraph))
            self._paragraph = None
        elif tag in {"td", "th"} and self._row is not None and self._cell is not None:
            cells = self._row["cells"]
            assert isinstance(cells, list)
            cells.append(_clean(" ".join(self._cell)))
            self._cell = None
            self._header_cell = False
            self._info_cell = False
            self._paragraph = None
        elif tag == "a":
            self._anchor = None
        elif tag == "tr" and self._row is not None:
            self.rows.append(self._row)
            self._row = None
            self._cell = None
            self._anchor = None
        elif tag == "h1" and self._heading is not None:
            self.heading = _clean(" ".join(self._heading))
            self._heading = None

    def handle_data(self, data: str) -> None:
        if self._ignored:
            return
        if self._paragraph is not None:
            self._paragraph.append(data)
        cleaned = _clean(data)
        if not cleaned:
            return
        self.text.append(cleaned)
        if self._cell is not None:
            self._cell.append(cleaned)
        if self._anchor is not None:
            anchor_text = self._anchor["text"]
            assert isinstance(anchor_text, list)
            anchor_text.append(cleaned)
        if self._heading is not None:
            self._heading.append(cleaned)


def _clean(value: str) -> str:
    return _SPACE.sub(" ", value).strip()


def _parse(html: str, *, listings: bool = False) -> _MarkupParser:
    parser = _MarkupParser(listings=listings)
    parser.feed(html)
    return parser


def _first_line(value: str) -> str:
    return _clean(value.split("\n", 1)[0])


def _number_or_none(value: str) -> float | None:
    match = _PRICE.fullmatch(value)
    if not match:
        return None
    number = float(match.group(1).replace(",", ""))
    return number if math.isfinite(number) else None


def _family(model_id: str) -> str:
    prefix = model_id.split("-", 1)[0]
    return {
        "gpt": "GPT", "claude": "Claude", "gemini": "Gemini", "grok": "Grok", "glm": "GLM",
        "deepseek": "DeepSeek", "kimi": "Kimi", "qwen": "Qwen", "minimax": "MiniMax",
    }.get(prefix, "Other")


def parse_priceai_standard_models(html: str) -> set[str]:
    """Read model labels from PriceAI's standard-model comparison table."""
    models: set[str] = set()
    for row in _parse(html).rows:
        cells = row["cells"]
        assert isinstance(cells, list)
        if not cells:
            continue
        cell_text = _clean(str(cells[0]))
        label_match = _MODEL_LABEL_RE.match(cell_text) or _MODEL_LABEL_RE.match(_first_line(cell_text))
        label = _clean(label_match.group("label")) if label_match else _first_line(cell_text)
        model_id = normalize_gateway_model_id(label)
        if model_id and model_id not in {"标准模型", "模型"}:
            models.add(model_id)
    return models


def discover_gateway_listings(html: str) -> list[GatewayListing]:
    """Discover only CardNav's directly rendered one-level gateway detail pages."""
    listings: dict[str, GatewayListing] = {}
    for row in _parse(html, listings=True).rows:
        anchors = row["anchors"]
        cells = row["cells"]
        assert isinstance(anchors, list) and isinstance(cells, list)
        if len(cells) not in (4, 5):
            continue
        score = None
        if len(cells) == 5:
            if not re.fullmatch(r"\d+(?:\.\d+)?", cells[2]):
                continue
            score = _number_or_none(cells[2])
        detail_url = name = host = ""
        for anchor in anchors:
            href = str(anchor.get("href") or "")
            # Validate the literal path before any URL normalization can erase traversal.
            if href.startswith("/"):
                href = CARDNAV_ORIGIN + href
            if is_allowed_cardnav_detail_url(href):
                detail_url = detail_url or href
                text = _clean(" ".join(anchor["text"]))
                if href == detail_url and not name and text not in _LIST_ACTIONS:
                    name = text
            elif not host and href.startswith("https://"):
                try:
                    parsed = urlsplit(href)
                except ValueError:
                    continue
                if parsed.hostname and parsed.hostname != "cardnav.xyz" and parsed.username is None:
                    host = parsed.hostname.casefold()
        if not detail_url or not name or not host:
            continue
        summary = str(row.get("summary", ""))
        if not summary:
            parts = row["info_parts"]
            assert isinstance(parts, list)
            summary = " ".join(part for part in parts
                               if part not in _LIST_ACTIONS and not re.fullmatch(r"https://\S+", part, re.I))
            summary = summary.removeprefix(name).strip()
        listing = GatewayListing(detail_url.rsplit("/", 1)[1], detail_url, host, name, summary, score)
        listings.setdefault(listing.slug, listing)
    return list(listings.values())


def _metric(text: str, label: str, multiplier: float = 1.0) -> float | None:
    match = re.search(rf"{re.escape(label)}\s*[:：]?\s*(\d+(?:\.\d+)?)", text)
    return float(match.group(1)) * multiplier if match else None


def parse_cardnav_gateway_detail(
    listing: GatewayListing,
    html: str,
    *,
    allowed_models: set[str],
    observed_at: str,
) -> dict[str, object]:
    """Map one public detail page to a single gateway raw record with model price metadata."""
    parser = _parse(html)
    deduped: dict[str, dict[str, object]] = {}
    unit_column = 2
    for row in parser.rows:
        cells = row["cells"]
        assert isinstance(cells, list)
        if len(cells) >= 4 and cells[1:4] == ["模型", "分组", "单位"]:
            unit_column = 3
            continue
        if len(cells) >= 3 and cells[1:3] == ["模型", "单位"]:
            unit_column = 2
            continue
        if len(cells) < unit_column + 5 or not str(cells[0]).strip().isdigit():
            continue
        model_id = normalize_gateway_model_id(str(cells[1]))
        if model_id not in allowed_models:
            model_id = re.sub(r"(?<=\d)-(?=\d)", ".", model_id)
            if model_id not in allowed_models:
                continue
        prices = {
            field: _number_or_none(str(cells[index]))
            for index, field in enumerate(_PRICE_FIELDS, start=unit_column + 1)
        }
        # An unpriced composite channel must not overwrite a priced channel for the same model.
        if all(price is None for price in prices.values()):
            continue
        deduped[model_id] = {
            "model_id": model_id,
            "model_family": _family(model_id),
            "billing_unit": _clean(str(cells[unit_column])),
            **prices,
        }
    page_text = " ".join(parser.text)
    availability = _metric(page_text, "可访问性")
    latency_seconds = _metric(page_text, "平均响应")
    return {
        "normalized_site": listing.host,
        "site_name": parser.heading or listing.name,
        "display_name": parser.heading or listing.name,
        "url": f"https://{listing.host}",
        "summary": listing.summary or parser.description,
        "observed_at": observed_at,
        "provenance": "cardnav-browser",
        "metadata_json": {
            "site_score": listing.score,
            "availability_percent": availability,
            "avg_success_latency_ms": int(latency_seconds * 1000) if latency_seconds is not None else None,
            "models": list(deduped.values()),
        },
    }


def _source_mapping(source) -> dict[str, object]:  # noqa: ANN001
    return {
        "id": source.source_id,
        "name": source.name,
        "source_class": source.source_class,
        "priority": source.priority,
        "public_url": source.url,
    }


def build_cardnav_captures(
    model_source,
    model_html: str,
    list_source,
    list_html: str,
    detail_pages: dict[str, str],
    *,
    observed_at: str,
) -> list[SourceCapture]:  # noqa: ANN001
    """Build raw-only captures; model catalog and list are audit payloads, details are records."""
    allowed_models = parse_priceai_standard_models(model_html)
    if not allowed_models:
        raise RuntimeError("PriceAI standard model catalog is empty")
    captures = [
        SourceCapture(source=_source_mapping(model_source), body=model_html, rows=[], content_type="text/html", kind=model_source.record_kind),
        SourceCapture(source=_source_mapping(list_source), body=list_html, rows=[], content_type="text/html", kind=list_source.record_kind),
    ]
    for listing in discover_gateway_listings(list_html):
        html = detail_pages.get(listing.detail_url)
        if html is None:
            continue
        # Publisher replaces all prices for a winning host. Never publish an empty replacement.
        rows = []
        try:
            row = parse_cardnav_gateway_detail(listing, html, allowed_models=allowed_models, observed_at=observed_at)
            if any(model.get(field) is not None for model in row["metadata_json"]["models"] for field in _PRICE_FIELDS):
                rows.append(row)
        except (ValueError, TypeError, OverflowError, AssertionError):
            pass  # A malformed detail is still retained as an audit payload.
        captures.append(SourceCapture(source=_source_mapping(list_source), body=html, rows=rows, content_type="text/html", kind=list_source.record_kind))
    if not any(capture.rows for capture in captures):
        raise RuntimeError("CardNav: no valid gateway details with standard model prices")
    return captures
