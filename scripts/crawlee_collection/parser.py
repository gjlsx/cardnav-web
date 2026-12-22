"""Page-type parsers that turn PriceAI browser HTML into existing raw contracts."""
from __future__ import annotations

import json
import math
import re
from collections.abc import Callable, Iterator
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlsplit

from scripts.collection.collection_lib.pipeline import SourceCapture

from .gateway import _family, normalize_gateway_model_id, parse_priceai_standard_models
from .sources import (
    PRICEAI_ORIGIN, BrowserSource, is_allowed_priceai_product_detail_url, is_allowed_priceai_transit_detail_url,
)


_PRICE_RE = re.compile(r"([¥￥$])\s*([0-9]+(?:\.[0-9]+)?)")
_SPACE_RE = re.compile(r"\s+")
_SLUG_RE = re.compile(r"[^a-z0-9]+")
_SHOP_SUFFIX_RE = re.compile(r"\s*(月卡|年卡|季卡|周卡|订阅|套餐)\s*$", re.IGNORECASE)
_FAMILY_PLAN_RE = re.compile(
    r"(ChatGPT|Claude|Gemini|Grok)[\s\S]{0,120}?(Free|Go|Plus|Pro 20x|Pro 5x|Pro|Max 20x|Max 5x|Max)\s*\$([0-9]+(?:\.[0-9]+)?)\s*/月",
    re.IGNORECASE,
)
_FAMILY_RE = re.compile(r"(ChatGPT|Claude|Gemini|Grok)", re.IGNORECASE)
_OFFICIAL_PRICE_SPAN_RE = re.compile(
    r"<span[^>]*>\s*([^<]{1,40}?)\s*</span>\s*<span[^>]*>\s*\$([0-9]+(?:\.[0-9]+)?)\s*/月",
    re.IGNORECASE,
)
_CANONICAL_FAMILY = {"chatgpt": "ChatGPT", "claude": "Claude", "gemini": "Gemini", "grok": "Grok"}
_SKIP_HOSTS = ("priceai.cc", "stripe.com", "twitter.com", "facebook.com", "google.com", "cloudflare.com")
_HVOYAI_DETAIL_PATH_RE = re.compile(r"^/sites/([a-z0-9-]+)/?$", re.IGNORECASE)


class _CollectionCardParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.cards: list[dict[str, Any]] = []
        self._card: dict[str, Any] | None = None
        self._tag_stack: list[str] = []
        self._anchor_text: list[str] | None = None
        self._heading_text: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key: value or "" for key, value in attrs}
        if tag == "article" and values.get("data-collection-card"):
            self._card = {"type": values["data-collection-card"], "country": values.get("data-country", ""), "text": [], "anchors": [], "headings": []}
        if self._card is None:
            return
        self._tag_stack.append(tag)
        if tag == "a":
            self._anchor_text = []
            self._card["anchors"].append({"href": values.get("href", ""), "text": self._anchor_text})
        if tag in {"h1", "h2", "h3", "h4"}:
            self._heading_text = []
            self._card["headings"].append(self._heading_text)

    def handle_endtag(self, tag: str) -> None:
        if self._card is None:
            return
        if self._tag_stack:
            self._tag_stack.pop()
        if tag == "a":
            self._anchor_text = None
        if tag in {"h1", "h2", "h3", "h4"}:
            self._heading_text = None
        if tag == "article":
            self.cards.append(self._card)
            self._card = None
            self._anchor_text = None
            self._heading_text = None

    def handle_data(self, data: str) -> None:
        if self._card is None:
            return
        text = _clean_text(data)
        if not text:
            return
        self._card["text"].append(text)
        if self._anchor_text is not None:
            self._anchor_text.append(text)
        if self._heading_text is not None:
            self._heading_text.append(text)


def _clean_text(value: str) -> str:
    return _SPACE_RE.sub(" ", value).strip()


def _slug(value: str) -> str:
    return _SLUG_RE.sub("-", value.casefold()).strip("-")


def _first_heading(card: dict[str, Any]) -> str:
    for parts in card["headings"]:
        value = _clean_text(" ".join(parts))
        if value:
            return value
    return ""


def _first_anchor(card: dict[str, Any]) -> tuple[str, str]:
    for anchor in card["anchors"]:
        href = str(anchor["href"])
        host = urlsplit(href).hostname
        if host:
            return host.casefold(), _clean_text(" ".join(anchor["text"]))
    return "", ""


def _price_fields(text: str) -> dict[str, Any]:
    match = _PRICE_RE.search(text)
    if not match:
        return {"price": None, "currency": None}
    return {"price": float(match.group(2)), "currency": "CNY" if match.group(1) in {"¥", "￥"} else "USD"}


def _source_mapping(source: BrowserSource) -> dict[str, Any]:
    return {
        "id": source.source_id,
        "name": source.name,
        "source_class": source.source_class,
        "priority": source.priority,
        "public_url": source.url,
    }


def _hvoyai_reference_slug(url: str) -> str:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or (parsed.hostname or "").casefold() != "www.hvoyai.com":
        return ""
    match = _HVOYAI_DETAIL_PATH_RE.fullmatch(parsed.path)
    return match.group(1).casefold() if match else ""


def _optional_number(value: Any) -> float | int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value if value == value else None
    return None


def parse_hvoyai_reference_json(source: BrowserSource, body: str, *, observed_at: str) -> SourceCapture:
    """Parse the single Hvoy public JSON source into raw-only reference rows.

    Hvoy exposes its own detail-page URLs, not merchant homepages.  The safe
    detail slug is therefore used only as an opaque raw identity and the rows
    are never published as AIGATE gateway sites.
    """
    if source.page_type != "hvoyai_transit_reference_json":
        raise ValueError(f"unexpected Hvoy reference source page type: {source.page_type}")
    try:
        payload = json.loads(body)
    except json.JSONDecodeError as exc:
        raise ValueError("Hvoy reference response is not valid JSON") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("sites"), list):
        raise ValueError("Hvoy reference response has no sites list")
    source_updated_at = str(payload.get("generatedAt") or payload.get("updatedDate") or "")
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in payload["sites"]:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "").strip()
        slug = _hvoyai_reference_slug(url)
        name = _clean_text(str(item.get("name") or ""))
        if not slug or not name or slug in seen:
            continue
        seen.add(slug)
        models = [str(model).strip() for model in item.get("models") or [] if str(model).strip()]
        rank = _optional_number(item.get("rank"))
        rows.append(
            {
                "normalized_site": f"hvoyai-reference-{slug}.invalid",
                "site_name": name,
                "display_name": name,
                "summary": _clean_text(str(item.get("description") or "")),
                "url": url,
                "observed_at": observed_at,
                "provenance": "hvoyai-github-reference",
                "metadata_json": {
                    "source_rank": int(rank) if rank is not None else None,
                    "source_updated_at": source_updated_at or None,
                    "hvoyai_detail_url": url,
                    "reference_key": slug,
                    "model_count": int(item["modelCount"]) if _optional_number(item.get("modelCount")) is not None else None,
                    "model_families": models,
                    "uptime": _optional_number(item.get("uptime")),
                    "latency_ms": _optional_number(item.get("latencyMs")),
                    "user_rating": _optional_number(item.get("userRating")),
                    "rating_count": int(item["ratingCount"]) if _optional_number(item.get("ratingCount")) is not None else None,
                    "payment_methods": [str(value).strip() for value in item.get("paymentMethods") or [] if str(value).strip()],
                    "supports_refund": item.get("supportsRefund") if isinstance(item.get("supportsRefund"), bool) else None,
                    "supports_invoice": item.get("supportsInvoice") if isinstance(item.get("supportsInvoice"), bool) else None,
                },
            }
        )
    return SourceCapture(source=_source_mapping(source), body=body, rows=rows, content_type="application/json", kind=source.record_kind)


def _parse_shop(card: dict[str, Any], observed_at: str) -> dict[str, Any] | None:
    host, anchor_name = _first_anchor(card)
    heading = _first_heading(card)
    sku = _slug(_SHOP_SUFFIX_RE.sub("", heading))
    if not host or not sku:
        return None
    text = " ".join(card["text"])
    return {
        "normalized_site": host,
        "site_name": anchor_name or host,
        "canonical_sku": sku,
        "model_or_plan": heading,
        "display_name": heading,
        "stock_status": "out_of_stock" if "缺货" in text else "in_stock",
        "observed_at": observed_at,
        "provenance": "priceai-browser",
        **_price_fields(text),
    }


def _parse_official(card: dict[str, Any], observed_at: str) -> dict[str, Any] | None:
    plan = _first_heading(card)
    country = str(card.get("country") or "").strip().upper()
    if not plan or not country or len(country) != 2:
        return None
    text = " ".join(card["text"])
    return {
        "plan_slug": _slug(plan),
        "model_or_plan": plan,
        "display_name": plan,
        "country_code": country,
        "region": country,
        "observed_at": observed_at,
        "provenance": "priceai-browser",
        **_price_fields(text),
    }


def _parse_gateway(card: dict[str, Any], observed_at: str) -> dict[str, Any] | None:
    host, anchor_name = _first_anchor(card)
    heading = _first_heading(card)
    if not host:
        return None
    text = " ".join(card["text"])
    return {
        "normalized_site": host,
        "site_name": heading or anchor_name or host,
        "display_name": heading or anchor_name or host,
        "model_or_plan": text,
        "observed_at": observed_at,
        "provenance": "priceai-browser",
        **_price_fields(text),
    }


def _skip_host(host: str) -> bool:
    lowered = host.casefold()
    return any(part in lowered for part in _SKIP_HOSTS)


# A Flight record can be split anywhere, even in a JSON string escape.
_FLIGHT_PUSH = re.compile(r'\bself\.__next_f\.push\(\s*\[\s*1\s*,\s*')
_FLIGHT_TEXT = re.compile(r'("[^"\\]*(?:\\.[^"\\]*)*")\s*\]\s*\)')
_FLIGHT_CONTAINER = re.compile(r"[\[{]")
_EXTRA_FAMILIES = {"doubao": "Doubao", "minimax": "MiniMax", "llama": "Llama", "mistral": "Mistral"}
_IN_STOCK = {"available", "in_stock", "low_stock"}


def extract_nextjs_rsc_stream(html: str) -> str:
    chunks = []
    offset = 0
    while marker := _FLIGHT_PUSH.search(html, offset):
        text = _FLIGHT_TEXT.match(html, marker.end())
        if not text:
            return ""  # Never splice across a missing or malformed chunk.
        try:
            chunks.append(json.loads(text[1]))
        except ValueError:
            return ""
        offset = text.end()
    return "".join(chunks)


def _flight_objects(html: str) -> Iterator[dict[str, Any]]:
    """Decode complete Flight containers, keeping sibling props in their own object."""
    stream = extract_nextjs_rsc_stream(html)
    decoder = json.JSONDecoder()
    offset = 0
    while start := _FLIGHT_CONTAINER.search(stream, offset):
        try:
            value, offset = decoder.raw_decode(stream, start.start())
        except (ValueError, RecursionError):
            # Do not salvage inner arrays from a truncated record.
            newline = stream.find("\n", start.start())
            if newline < 0:
                return
            offset = newline + 1
            continue
        pending = [value]
        while pending:
            item = pending.pop()
            if isinstance(item, dict):
                yield item
                pending.extend(reversed(item.values()))
            elif isinstance(item, list):
                pending.extend(reversed(item))


class _PriceAiLinks(HTMLParser):
    def __init__(self, allowed: Callable[[str], bool]) -> None:
        super().__init__()
        self.allowed = allowed
        self.urls: dict[str, None] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a":
            return
        href = dict(attrs).get("href") or ""
        url = PRICEAI_ORIGIN + href if href.startswith("/") else href
        if self.allowed(url):
            self.urls[url] = None


def discover_priceai_transit_detail_urls(html: str) -> list[str]:
    links = _PriceAiLinks(is_allowed_priceai_transit_detail_url)
    links.feed(html)
    return list(links.urls)


def discover_priceai_product_detail_urls(html: str) -> list[str]:
    links = _PriceAiLinks(is_allowed_priceai_product_detail_url)
    links.feed(html)
    return list(links.urls)


def _text(value: Any) -> str:
    return _clean_text(value) if isinstance(value, str) else ""


def _public_host(value: Any, fallback: Any) -> str:
    try:
        parsed = urlsplit(_text(value) or _text(fallback))
        host = (parsed.hostname or "").casefold().rstrip(".")
    except ValueError:
        return ""
    if parsed.scheme not in ("https", "http") or parsed.username is not None or _skip_host(host):
        return ""
    return host if re.fullmatch(r"[\w-]+(?:\.[\w-]+)+", host) else ""


def _nonnegative(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        return None
    try:
        return float(value) if math.isfinite(value) else None
    except OverflowError:
        return None


def _transit_quote(item: dict[str, Any], model_id: str) -> dict[str, Any] | None:
    mode = item.get("billingMode")
    if mode == "token":
        if item.get("fixedPrice") is not None:
            return None  # Conflicting fixed charge and token rate.
        multiplier = _nonnegative(item.get("modelMultiplier"))
        if multiplier is None and _nonnegative(item.get("stationGroupMultiplier")) is None:
            return None
        fields = ("inputPrice", "outputPrice", "cacheReadPrice", "cacheWritePrice")
        values = [_nonnegative(item.get(key)) for key in fields]
        if any(item.get(key) is not None and price is None for key, price in zip(fields, values)):
            return None
        if all(price is None for price in values):
            if multiplier is None:
                return None
            values[:2] = [multiplier, multiplier]
        unit = "倍率"  # The four upstream columns are already effective rates.
    elif mode in ("per_request", "fixed"):
        fixed = _nonnegative(item.get("fixedPrice"))
        currency = _text(item.get("fixedPriceCurrency"))
        label = _text(item.get("fixedPriceUnit"))
        if fixed is None or not currency or not label:
            return None
        unit = f"{currency} / {'次' if label == 'request' else label}"
        values = [fixed, None, None, None]
    else:
        return None
    family = _family(model_id)
    if family == "Other":
        family = _EXTRA_FAMILIES.get(model_id.split("-", 1)[0]) or _text(item.get("family")) or "Other"
    return {
        "model_id": model_id, "model_family": family, "billing_unit": unit,
        "input_price": values[0], "output_price": values[1],
        "cache_input_price": values[2], "cache_output_price": values[3],
    }


def _quote_rank(quote: dict[str, Any]) -> tuple[float, ...]:
    return tuple(quote[k] if quote[k] is not None else math.inf for k in ("input_price", "output_price"))


def parse_priceai_transit_detail(
    detail_url: str, html: str, *, allowed_models: set[str], observed_at: str,
) -> dict[str, Any] | None:
    if not is_allowed_priceai_transit_detail_url(detail_url):
        return None
    for block in _flight_objects(html):
        station = block.get("station")
        if not isinstance(station, dict):
            continue
        prices = station.get("prices", block.get("prices"))
        if not isinstance(prices, list):
            continue
        host = _public_host(station.get("websiteUrl"), station.get("apiBaseUrl"))
        name = _text(station.get("name"))
        if not host or not name:
            continue
        models = {}
        for item in prices:
            if not isinstance(item, dict):
                continue
            model_id = normalize_gateway_model_id(_text(item.get("standardModel")))
            if model_id not in allowed_models:
                continue
            quote = _transit_quote(item, model_id)
            if not quote:
                continue
            key = (model_id, quote["billing_unit"])
            if key not in models or _quote_rank(quote) < _quote_rank(models[key]):
                models[key] = quote
        if not models:
            continue
        metrics = station.get("availability")
        if not isinstance(metrics, dict):
            metrics = {}
        rate = _nonnegative(metrics.get("sevenDayRate"))
        percent = None
        if rate is not None and 0 < rate <= 100:
            percent = round(rate * 100, 2) if rate <= 1 else rate
        latency = _nonnegative(metrics.get("avgLatency7dMs", station.get("avgLatency7dMs")))
        if latency is None:
            latency = _nonnegative(metrics.get("latestLatencyMs", station.get("latestLatencyMs")))
        return {
            "normalized_site": host, "url": f"https://{host}", "site_name": name, "display_name": name,
            "summary": _text(station.get("summary")), "observed_at": observed_at, "provenance": "priceai-browser",
            "metadata_json": {
                "availability_percent": percent, "avg_success_latency_ms": int(latency) if latency is not None else None,
                "models": list(models.values()),
            },
        }
    return None


def _unicode_slug(text: str) -> str:
    return re.sub(r"[^\w]+", "-", text.strip().casefold(), flags=re.UNICODE).strip("-_")


def parse_priceai_product_detail(detail_url: str, html: str, *, observed_at: str) -> list[dict[str, Any]]:
    if not is_allowed_priceai_product_detail_url(detail_url):
        return []
    rows = []
    for block in _flight_objects(html):
        offers = block.get("offers")
        if not isinstance(offers, list):
            continue
        for offer in offers:
            if not isinstance(offer, dict) or offer.get("hidden") is True:
                continue
            status = offer.get("effectiveStatus")
            if status is None or (isinstance(status, str) and not status.strip()):
                status = offer.get("status")
            price = _nonnegative(offer.get("price"))
            if _text(status) not in _IN_STOCK or price is None:
                continue
            host = _public_host(offer.get("url"), offer.get("shopUrl"))
            if host.startswith("www.") and host.count(".") >= 2:
                host = host[4:]
            title = _text(offer.get("sourceTitle"))
            sku = _unicode_slug(_SHOP_SUFFIX_RE.sub("", title))
            if not sku:
                product_id = offer.get("canonicalProductId")
                sku = _unicode_slug(str(product_id) if type(product_id) is int else _text(product_id))
            if not host or not title or not sku:
                continue
            rows.append({
                "normalized_site": host, "site_name": _text(offer.get("sourceStoreName")) or _text(offer.get("sourceName")) or host,
                "canonical_sku": sku, "model_or_plan": title, "display_name": title,
                "platform_family": _text(offer.get("categorySlug")), "currency": _text(offer.get("currency")) or "CNY",
                "price": price, "stock_status": "in_stock", "observed_at": observed_at, "provenance": "priceai-browser",
            })
    return rows


def _audit_page(source: BrowserSource, body: str, url: str = "") -> SourceCapture:
    mapping = _source_mapping(source)
    if url:
        mapping["public_url"] = url
    return SourceCapture(source=mapping, body=body, rows=[], content_type="text/html", kind=source.record_kind)


def _better_station(candidate: dict[str, Any], current: dict[str, Any]) -> bool:
    new = candidate["metadata_json"]["models"]
    old = current["metadata_json"]["models"]
    if len(new) != len(old):
        return len(new) > len(old)
    # Only replace equal coverage when the same units improve without a regression.
    before = {(q["model_id"], q["billing_unit"]): _quote_rank(q) for q in old}
    after = {(q["model_id"], q["billing_unit"]): _quote_rank(q) for q in new}
    return before.keys() == after.keys() and before != after and all(after[k] <= before[k] for k in before)


def build_priceai_transit_captures(
    model_source: BrowserSource, model_html: str, list_source: BrowserSource, list_html: str,
    detail_pages: dict[str, str], *, observed_at: str, max_items_per_run: int = 0,
) -> list[SourceCapture]:
    allowed_models = parse_priceai_standard_models(model_html)
    if not allowed_models:
        raise RuntimeError("PriceAI standard model catalog is empty")
    captures = [_audit_page(model_source, model_html), _audit_page(list_source, list_html)]
    sites = {}
    for url, html in detail_pages.items():
        capture = _audit_page(list_source, html, url)
        captures.append(capture)
        try:
            row = parse_priceai_transit_detail(url, html, allowed_models=allowed_models, observed_at=observed_at)
        except (ValueError, TypeError, OverflowError):
            continue  # Preserve the malformed detail for audit, never emit empty coverage.
        if not row:
            continue
        host = row["normalized_site"]
        # Publish one complete station, never combine prices from different pages.
        if host not in sites or _better_station(row, sites[host][1]):
            sites[host] = (capture, row)
    if not sites:
        raise RuntimeError("PriceAI: no valid transit details with standard model prices")
    for capture, row in list(sites.values())[:max_items_per_run or None]:
        capture.rows.append(row)
    return captures


def build_priceai_subscription_captures(
    list_source: BrowserSource, list_html: str, detail_pages: dict[str, str], *,
    observed_at: str, max_items_per_run: int = 0,
) -> list[SourceCapture]:
    captures = [_audit_page(list_source, list_html)]
    by_sku = {}
    by_title = {}
    for url, html in detail_pages.items():
        capture = _audit_page(list_source, html, url)
        captures.append(capture)
        for row in parse_priceai_product_detail(url, html, observed_at=observed_at):
            host = row["normalized_site"]
            for index, key in ((by_sku, row["canonical_sku"]), (by_title, row["model_or_plan"])):
                identity = (host, key)
                if identity not in index or row["price"] < index[identity][1]["price"]:
                    index[identity] = (capture, row)
    # Raw identity is the SKU, while the current publisher replaces by display title.
    winners = [(capture, row) for capture, row in by_sku.values()
               if by_title[(row["normalized_site"], row["model_or_plan"])][1] is row]
    if not winners:
        raise RuntimeError("PriceAI: no valid in-stock product offers")
    for capture, row in winners[:max_items_per_run or None]:
        capture.rows.append(row)
    return captures


def _decode_embedded(html: str) -> str:
    return html.replace('\\"', '"').replace("\\u0022", '"')


def _json_objects(html: str) -> list[dict[str, Any]]:
    text = _decode_embedded(html)
    objects: list[dict[str, Any]] = []
    for match in re.finditer(r"\{", text):
        start = match.start()
        depth = 0
        for index, char in enumerate(text[start:], start):
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    blob = text[start : index + 1]
                    if 20 < len(blob) < 8000:
                        try:
                            payload = json.loads(blob)
                        except json.JSONDecodeError:
                            payload = None
                        if isinstance(payload, dict):
                            objects.append(payload)
                    break
        if len(objects) >= 400:
            break
    return objects


def _parse_shop_listing(payload: dict[str, Any], observed_at: str) -> dict[str, Any] | None:
    url = str(payload.get("url") or "")
    host = urlsplit(url).hostname
    title = str(payload.get("sourceTitle") or "")
    store = str(payload.get("sourceStoreName") or payload.get("sourceName") or "")
    if not host or not title or not store or _skip_host(host):
        return None
    sku = _slug(_SHOP_SUFFIX_RE.sub("", title))
    if not sku:
        return None
    status = str(payload.get("status") or "").casefold()
    return {
        "normalized_site": host.casefold(),
        "site_name": store,
        "canonical_sku": sku,
        "model_or_plan": title,
        "display_name": title,
        "stock_status": "out_of_stock" if status in {"out_of_stock", "缺货"} else "in_stock",
        "observed_at": observed_at,
        "provenance": "priceai-browser",
        "price": float(payload["price"]) if payload.get("price") is not None else None,
        "currency": payload.get("currency") or ("CNY" if payload.get("price") is not None else None),
    }


def _parse_official_listing(payload: dict[str, Any], observed_at: str) -> dict[str, Any] | None:
    if str(payload.get("type") or "").casefold() != "official":
        return None
    name = str(payload.get("name") or payload.get("id") or "")
    slug = _slug(str(payload.get("id") or name))
    if not name or not slug:
        return None
    return {
        "plan_slug": slug,
        "model_or_plan": name,
        "display_name": name,
        "country_code": "US",
        "region": "US",
        "observed_at": observed_at,
        "provenance": "priceai-browser",
        "price": None,
        "currency": None,
    }


def _official_plan_row(name: str, amount: str, observed_at: str) -> dict[str, Any]:
    return {
        "plan_slug": _slug(name),
        "model_or_plan": name,
        "display_name": name,
        "country_code": "US",
        "region": "US",
        "observed_at": observed_at,
        "provenance": "priceai-browser",
        "price": float(amount),
        "currency": "USD",
    }


def _parse_official_plan_spans(html: str, observed_at: str) -> list[dict[str, Any]]:
    """Read rendered PriceAI plan rows where the name and `$N/月` are sibling spans."""
    rows = []
    text = _decode_embedded(html)
    for match in _OFFICIAL_PRICE_SPAN_RE.finditer(text):
        label = _clean_text(match.group(1))
        if not label or "$" in label or "限额" in label:
            continue
        row_start = text.rfind("<tr", 0, match.start())
        scope = text[row_start:match.start()] if row_start != -1 else text[max(0, match.start() - 2500):match.start()]
        families = _FAMILY_RE.findall(scope)
        family = _CANONICAL_FAMILY.get(families[-1].casefold()) if families else ""
        name = label if not family or label.casefold().startswith(family.casefold()) else f"{family} {label}"
        rows.append(_official_plan_row(name, match.group(2), observed_at))
    return rows


def _parse_official_plans(html: str, observed_at: str) -> list[dict[str, Any]]:
    rows = []
    for match in _FAMILY_PLAN_RE.finditer(html):
        family, plan, amount = match.group(1), match.group(2), match.group(3)
        rows.append(_official_plan_row(f"{family} {plan}", amount, observed_at))
    rows.extend(_parse_official_plan_spans(html, observed_at))
    return rows


def _parse_gateway_listing(payload: dict[str, Any], observed_at: str) -> dict[str, Any] | None:
    if payload.get("sourceStoreName") or str(payload.get("type") or "").casefold() == "official":
        return None
    url = str(payload.get("url") or payload.get("homepage") or "")
    host = urlsplit(url).hostname
    name = str(payload.get("siteName") or payload.get("name") or "")
    if not host or not name or _skip_host(host):
        return None
    return {
        "normalized_site": host.casefold(),
        "site_name": name,
        "display_name": name,
        "model_or_plan": name,
        "observed_at": observed_at,
        "provenance": "priceai-browser",
        "price": float(payload["price"]) if isinstance(payload.get("price"), (int, float)) else None,
        "currency": None,
    }


def _unique_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unique: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for row in rows:
        key = (str(row.get("normalized_site") or row.get("plan_slug") or ""), str(row.get("canonical_sku") or row.get("country_code") or row.get("site_name") or ""))
        if key in seen:
            continue
        seen.add(key)
        unique.append(row)
    return unique


def _parse_live_rows(source: BrowserSource, html: str, observed_at: str) -> list[dict[str, Any]]:
    objects = _json_objects(html)
    if source.page_type == "card_subscriptions":
        return _unique_rows(row for payload in objects for row in [_parse_shop_listing(payload, observed_at)] if row)
    if source.page_type == "official_api":
        rows = [row for payload in objects for row in [_parse_official_listing(payload, observed_at)] if row]
        rows.extend(_parse_official_plans(html, observed_at))
        return _unique_rows(rows)
    return _unique_rows(row for payload in objects for row in [_parse_gateway_listing(payload, observed_at)] if row)


def parse_priceai_page(source: BrowserSource, html: str, *, observed_at: str) -> SourceCapture:
    """Parse allowlisted PriceAI markup or embedded public listings into existing contracts."""
    parser = _CollectionCardParser()
    parser.feed(html)
    parsers = {
        "card_subscriptions": ("shop", _parse_shop),
        "official_api": ("official", _parse_official),
        "transit_api": ("gateway", _parse_gateway),
    }
    expected_card_type, parse_card = parsers[source.page_type]
    rows = [row for card in parser.cards if card["type"] == expected_card_type for row in [parse_card(card, observed_at)] if row]
    if not rows:
        rows = _parse_live_rows(source, html, observed_at)
    return SourceCapture(source=_source_mapping(source), body=html, rows=rows, content_type="text/html", kind=source.record_kind)
