from __future__ import annotations

import asyncio
import re
from datetime import datetime, timedelta, timezone
from typing import Any
import httpx
from apify import Actor

TED_SEARCH_URL = "https://api.ted.europa.eu/v3/notices/search"

REQUEST_FIELDS = [
    "publication-number",
    "notice-identifier",
    "procedure-identifier",
    "notice-title",
    "notice-type",
    "form-type",
    "contract-nature",
    "official-language",
    "publication-date",
    "deadline-receipt-tender-date-lot",
    "deadline-receipt-request",
    "classification-cpv",
    "buyer-name",
    "buyer-country",
    "buyer-email",
    "total-value",
    "total-value-cur",
    "estimated-value-proc",
    "estimated-value-lot",
    "result-value-notice",
    "winner-name",
    "winner-identifier",
    "winner-country",
    "winner-internet-address",
    "links",
]

ISO2_TO_ISO3 = {
    "AT": "AUT",
    "BE": "BEL",
    "BG": "BGR",
    "HR": "HRV",
    "CY": "CYP",
    "CZ": "CZE",
    "DK": "DNK",
    "EE": "EST",
    "FI": "FIN",
    "FR": "FRA",
    "DE": "DEU",
    "GR": "GRC",
    "EL": "GRC",
    "HU": "HUN",
    "IE": "IRL",
    "IT": "ITA",
    "LV": "LVA",
    "LT": "LTU",
    "LU": "LUX",
    "MT": "MLT",
    "NL": "NLD",
    "PL": "POL",
    "PT": "PRT",
    "RO": "ROU",
    "SK": "SVK",
    "SI": "SVN",
    "ES": "ESP",
    "SE": "SWE",
    "NO": "NOR",
    "IS": "ISL",
    "LI": "LIE",
    "CH": "CHE",
    "GB": "GBR",
    "UK": "GBR",
}


def clean_str(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def to_float_opt(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        cleaned = value.strip().replace(",", "").replace("€", "").replace("$", "")
        if not cleaned:
            return None
        try:
            return float(cleaned)
        except ValueError:
            return None
    return None


def to_int(value: Any, default: int = 0) -> int:
    num = to_float_opt(value)
    return int(round(num)) if num is not None else default


def normalize_country_code(code: str) -> str:
    cleaned = re.sub(r"[^A-Za-z]", "", code or "").upper()
    if len(cleaned) == 2 and cleaned in ISO2_TO_ISO3:
        return ISO2_TO_ISO3[cleaned]
    if len(cleaned) == 3:
        return cleaned
    return ""


def flatten_str_list(value: Any) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()

    def walk(v: Any) -> None:
        if v is None:
            return
        if isinstance(v, str):
            c = clean_str(v)
            if c and c.lower() not in seen:
                seen.add(c.lower())
                out.append(c)
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            c = str(v)
            if c not in seen:
                seen.add(c)
                out.append(c)
        elif isinstance(v, list):
            for item in v:
                walk(item)
        elif isinstance(v, dict):
            for val in v.values():
                walk(val)

    walk(value)
    return out


def extract_multilingual_list(value: Any, preferred_lang: str = "eng") -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        c = clean_str(value)
        return [c] if c else []
    if isinstance(value, list):
        return flatten_str_list(value)
    if isinstance(value, dict):
        lang_order: list[str] = []
        for candidate in (preferred_lang.lower(), "eng"):
            if candidate not in lang_order:
                lang_order.append(candidate)
        for key in value.keys():
            kl = str(key).lower()
            if kl not in lang_order:
                lang_order.append(kl)

        lowered_map = {str(k).lower(): v for k, v in value.items()}
        for lang in lang_order:
            if lang in lowered_map:
                items = flatten_str_list(lowered_map[lang])
                if items:
                    return items
    return []


def extract_numeric_candidates(value: Any) -> list[float]:
    nums: list[float] = []

    def walk(v: Any) -> None:
        if v is None or isinstance(v, bool):
            return
        if isinstance(v, (int, float)):
            if float(v) > 0:
                nums.append(float(v))
        elif isinstance(v, str):
            f = to_float_opt(v)
            if f is not None and f > 0:
                nums.append(f)
        elif isinstance(v, list):
            for item in v:
                walk(item)
        elif isinstance(v, dict):
            for val in v.values():
                walk(val)

    walk(value)
    return nums


def normalize_ymd(value: Any) -> str:
    text = clean_str(value)
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", text)
    if m:
        return m.group(1)
    m8 = re.match(r"^(\d{4})(\d{2})(\d{2})$", text)
    if m8:
        return f"{m8.group(1)}-{m8.group(2)}-{m8.group(3)}"
    return text


def extract_best_link(links_obj: Any, fmt_keys: tuple[str, ...], preferred_lang: str = "eng") -> str:
    if not isinstance(links_obj, dict):
        return ""
    for fk in fmt_keys:
        bucket = links_obj.get(fk)
        if isinstance(bucket, str) and bucket.startswith(("http://", "https://")):
            return clean_str(bucket)
        if isinstance(bucket, dict):
            lowered = {str(k).lower(): v for k, v in bucket.items()}
            for lang in (preferred_lang.lower(), "eng", "mul", *lowered.keys()):
                val = lowered.get(lang)
                if isinstance(val, str) and val.startswith(("http://", "https://")):
                    return clean_str(val)
    return ""


def transform_notice(item: dict[str, Any], preferred_lang: str, today_ymd: str) -> dict[str, Any]:
    pub_num = clean_str(item.get("publication-number"))
    notice_id = clean_str(item.get("notice-identifier"))
    proc_id = clean_str(item.get("procedure-identifier"))

    titles = extract_multilingual_list(item.get("notice-title"), preferred_lang)
    title = titles[0] if titles else ""

    buyers = extract_multilingual_list(item.get("buyer-name"), preferred_lang)
    buyer_countries = [c.upper() for c in flatten_str_list(item.get("buyer-country"))]
    buyer_emails = flatten_str_list(item.get("buyer-email"))

    winners = extract_multilingual_list(item.get("winner-name"), preferred_lang)
    winner_ids = flatten_str_list(item.get("winner-identifier"))
    winner_countries = [c.upper() for c in flatten_str_list(item.get("winner-country"))]
    winner_urls = flatten_str_list(item.get("winner-internet-address"))

    form_types = flatten_str_list(item.get("form-type"))
    notice_types = flatten_str_list(item.get("notice-type"))
    contract_natures = flatten_str_list(item.get("contract-nature"))
    languages = [lang.upper() for lang in flatten_str_list(item.get("official-language"))]
    cpvs = flatten_str_list(item.get("classification-cpv"))

    form_type = form_types[0].lower() if form_types else ""
    notice_type = notice_types[0].lower() if notice_types else ""
    contract_nature = contract_natures[0].lower() if contract_natures else ""

    pub_date_raw = flatten_str_list(item.get("publication-date"))
    pub_date = normalize_ymd(pub_date_raw[0]) if pub_date_raw else ""

    raw_deadlines = [
        *flatten_str_list(item.get("deadline-receipt-tender-date-lot")),
        *flatten_str_list(item.get("deadline-receipt-request")),
    ]
    deadlines_ymd = sorted({normalize_ymd(d) for d in raw_deadlines if re.match(r"^\d{4}-\d{2}-\d{2}", normalize_ymd(d))})
    future_deadlines = [d for d in deadlines_ymd if d >= today_ymd]

    next_deadline = ""
    if form_type != "result":
        next_deadline = future_deadlines[0] if future_deadlines else (deadlines_ymd[0] if deadlines_ymd else "")

    is_open_now = bool(form_type != "result" and len(future_deadlines) > 0)

    total_vals = extract_numeric_candidates(item.get("total-value"))
    result_vals = extract_numeric_candidates(item.get("result-value-notice"))
    est_proc_vals = extract_numeric_candidates(item.get("estimated-value-proc"))
    est_lot_vals = extract_numeric_candidates(item.get("estimated-value-lot"))

    total_value = round(max(total_vals), 2) if total_vals else None
    result_value = round(max(result_vals), 2) if result_vals else None
    est_proc_value = round(max(est_proc_vals), 2) if est_proc_vals else None
    est_lot_sum = round(sum(est_lot_vals), 2) if est_lot_vals else None

    if form_type == "result":
        primary_value = result_value or total_value or est_proc_value or est_lot_sum
    else:
        primary_value = est_proc_value or total_value or est_lot_sum or result_value

    currencies = [c.upper() for c in flatten_str_list(item.get("total-value-cur"))]
    currency = currencies[0] if currencies else ("EUR" if primary_value is not None else "")

    links_obj = item.get("links")
    html_url = extract_best_link(links_obj, ("html", "htmlDirect"), preferred_lang)
    pdf_url = extract_best_link(links_obj, ("pdf", "pdfs"), preferred_lang)
    xml_url = extract_best_link(links_obj, ("xml",), preferred_lang)

    notice_url = html_url or (f"https://ted.europa.eu/en/notice/-/detail/{pub_num}" if pub_num else "")
    if not pdf_url and pub_num:
        pdf_url = f"https://ted.europa.eu/en/notice/{pub_num}/pdf"
    if not xml_url and pub_num:
        xml_url = f"https://ted.europa.eu/en/notice/{pub_num}/xml"

    return {
        "publicationNumber": pub_num,
        "noticeIdentifier": notice_id,
        "procedureIdentifier": proc_id,
        "publicationDate": pub_date,
        "formType": form_type,
        "noticeType": notice_type,
        "contractNature": contract_nature,
        "officialLanguages": languages[:10],
        "title": title,
        "buyerName": buyers[0] if buyers else "",
        "allBuyerNames": buyers[:10],
        "buyerCountry": buyer_countries[0] if buyer_countries else "",
        "allBuyerCountries": buyer_countries[:10],
        "buyerEmail": buyer_emails[0] if buyer_emails else "",
        "allBuyerEmails": buyer_emails[:10],
        "primaryValue": primary_value,
        "currency": currency,
        "totalValue": total_value,
        "estimatedProcedureValue": est_proc_value,
        "estimatedLotsTotalValue": est_lot_sum,
        "resultValue": result_value,
        "isOpenNow": is_open_now,
        "nextDeadline": next_deadline,
        "allDeadlines": deadlines_ymd[:15],
        "cpvCodes": cpvs[:20],
        "cpvCodesSummary": ", ".join(cpvs[:5]),
        "winnerNames": winners[:20],
        "winnerNamesSummary": ", ".join(winners[:4]),
        "winnerIdentifiers": winner_ids[:20],
        "winnerCountries": winner_countries[:10],
        "winnerWebsites": winner_urls[:10],
        "noticeUrl": notice_url,
        "pdfUrl": pdf_url,
        "xmlUrl": xml_url,
    }


def build_expert_query(
    custom_query: str,
    direct_pub_nums: list[str],
    form_type: str,
    countries: list[str],
    keyword: str,
    cpv_prefixes: list[str],
    contract_nature: str,
    days_back: int,
    only_open_deadlines: bool,
) -> tuple[str, str]:
    if custom_query:
        q = custom_query
        if "sort by" not in q.lower():
            q = f"{q} SORT BY publication-date DESC"
        return q, "ALL"

    if direct_pub_nums:
        joined = " ".join(direct_pub_nums)
        return f"publication-number IN ({joined})", "ALL"

    clauses: list[str] = []
    cutoff_ymd = (datetime.now(timezone.utc) - timedelta(days=days_back)).strftime("%Y%m%d")
    clauses.append(f"PD>={cutoff_ymd}")

    if form_type != "all":
        clauses.append(f"form-type={form_type}")

    if countries:
        if len(countries) == 1:
            clauses.append(f"buyer-country={countries[0]}")
        else:
            clauses.append(f"buyer-country IN ({' '.join(countries)})")

    if contract_nature != "all":
        clauses.append(f"contract-nature={contract_nature}")

    if cpv_prefixes:
        cpv_parts = [f"classification-cpv={p}*" if len(p) < 8 else f"classification-cpv={p}" for p in cpv_prefixes]
        if len(cpv_parts) == 1:
            clauses.append(cpv_parts[0])
        else:
            clauses.append("(" + " OR ".join(cpv_parts) + ")")

    if keyword:
        safe_kw = keyword.replace('"', " ").strip()
        if safe_kw:
            clauses.append(f'FT~"{safe_kw}"')

    if only_open_deadlines:
        today_compact = datetime.now(timezone.utc).strftime("%Y%m%d")
        clauses.append(f"(deadline-receipt-tender-date-lot>={today_compact} OR deadline-receipt-request>={today_compact})")

    query = " AND ".join(clauses) + " SORT BY publication-date DESC"
    scope = "ACTIVE" if (only_open_deadlines and days_back <= 30) else "ALL"
    return query, scope


async def post_ted_search(
    client: httpx.AsyncClient,
    payload: dict[str, Any],
) -> dict[str, Any] | None:
    for attempt in range(1, 4):
        try:
            resp = await client.post(TED_SEARCH_URL, json=payload)
            if resp.status_code in {429, 500, 502, 503, 504}:
                await asyncio.sleep(2.0 * attempt)
                continue
            if resp.status_code == 400:
                Actor.log.warning(f"TED API returned 400 Bad Request: {resp.text[:400]}")
                return None
            resp.raise_for_status()
            data = resp.json()
            return data if isinstance(data, dict) else None
        except Exception as exc:
            if attempt == 3:
                Actor.log.warning(f"TED API request failed: {exc}")
                return None
            await asyncio.sleep(1.5 * attempt)
    return None


async def main() -> None:
    async with Actor:
        actor_input = await Actor.get_input() or {}

        form_type = clean_str(actor_input.get("formType")).lower() or "all"
        if form_type not in {"all", "competition", "result", "planning"}:
            form_type = "all"

        raw_countries = actor_input.get("countries")
        countries: list[str] = []
        if isinstance(raw_countries, list):
            for entry in raw_countries:
                c3 = normalize_country_code(str(entry))
                if c3 and c3 not in countries:
                    countries.append(c3)

        keyword = clean_str(actor_input.get("keyword"))

        raw_cpvs = actor_input.get("cpvPrefixes")
        cpv_prefixes: list[str] = []
        if isinstance(raw_cpvs, list):
            for entry in raw_cpvs:
                digits = re.sub(r"\D", "", str(entry or ""))[:8]
                if digits and digits not in cpv_prefixes:
                    cpv_prefixes.append(digits)

        contract_nature = clean_str(actor_input.get("contractNature")).lower() or "all"
        if contract_nature not in {"all", "services", "supplies", "works"}:
            contract_nature = "all"

        only_open_deadlines = bool(actor_input.get("onlyOpenDeadlines", False))
        if only_open_deadlines and form_type == "all":
            form_type = "competition"

        min_value = max(0.0, to_float_opt(actor_input.get("minValue")) or 0.0)
        days_back = max(1, min(to_int(actor_input.get("daysBack"), 7), 365))
        preferred_lang = clean_str(actor_input.get("preferredLanguage")).lower() or "eng"
        custom_query = clean_str(actor_input.get("customQuery"))

        raw_direct = actor_input.get("directPublicationNumbers")
        direct_pub_nums: list[str] = []
        seen_direct: set[str] = set()
        if isinstance(raw_direct, list):
            for entry in raw_direct:
                cleaned = clean_str(entry)
                if cleaned and cleaned not in seen_direct:
                    seen_direct.add(cleaned)
                    direct_pub_nums.append(cleaned)

        sort_by = clean_str(actor_input.get("sortBy")).lower() or "date_desc"
        if sort_by not in {"date_desc", "value_desc", "deadline_asc"}:
            sort_by = "date_desc"

        max_items = max(1, min(to_int(actor_input.get("maxItems"), 100), 2000))

        query_str, scope = build_expert_query(
            custom_query=custom_query,
            direct_pub_nums=direct_pub_nums[:200],
            form_type=form_type,
            countries=countries,
            keyword=keyword,
            cpv_prefixes=cpv_prefixes,
            contract_nature=contract_nature,
            days_back=days_back,
            only_open_deadlines=only_open_deadlines,
        )
        Actor.log.info(f"Running TED Search API v3 query (scope={scope}): {query_str}")

        headers = {
            "User-Agent": "EU-TED-Procurement-Extractor/1.0 (+https://apify.com)",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        today_ymd = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        needs_extra_pool = bool(min_value > 0 or sort_by != "date_desc")
        target_pool = min(2000, max(max_items * 3, 200)) if needs_extra_pool else max_items
        page_limit = min(100, max(25, target_pool))
        max_pages = min(20, (target_pool + page_limit - 1) // page_limit)

        records: list[dict[str, Any]] = []
        seen_pubs: set[str] = set()
        total_available = 0

        async with httpx.AsyncClient(timeout=40.0, follow_redirects=True, headers=headers) as client:
            for page_num in range(1, max_pages + 1):
                body = {
                    "query": query_str,
                    "fields": REQUEST_FIELDS,
                    "page": page_num,
                    "limit": page_limit,
                    "scope": scope,
                }
                payload = await post_ted_search(client, body)
                if not payload:
                    break

                if page_num == 1:
                    total_available = to_int(payload.get("totalNoticeCount"), 0)

                notices = payload.get("notices")
                if not isinstance(notices, list) or not notices:
                    break

                for item in notices:
                    if not isinstance(item, dict):
                        continue
                    rec = transform_notice(item, preferred_lang, today_ymd)
                    key = rec["publicationNumber"] or rec["noticeIdentifier"]
                    if not key or key in seen_pubs:
                        continue
                    seen_pubs.add(key)
                    records.append(rec)

                if len(records) >= target_pool or len(notices) < page_limit:
                    break
                await asyncio.sleep(0.4)

        filtered: list[dict[str, Any]] = []
        for rec in records:
            if only_open_deadlines and not rec["isOpenNow"]:
                continue
            if min_value > 0:
                val = rec.get("primaryValue")
                if val is None or val < min_value:
                    continue
            filtered.append(rec)

        if sort_by == "value_desc":
            filtered.sort(key=lambda r: (r.get("primaryValue") or 0.0, r.get("publicationDate") or ""), reverse=True)
        elif sort_by == "deadline_asc":
            filtered.sort(key=lambda r: (r.get("nextDeadline") or "9999-12-31", r.get("publicationDate") or ""))
        else:
            filtered.sort(key=lambda r: (r.get("publicationDate") or "", r.get("publicationNumber") or ""), reverse=True)

        final_records = filtered[:max_items]

        chunk_size = 200
        for i in range(0, len(final_records), chunk_size):
            await Actor.push_data(final_records[i : i + chunk_size])

        Actor.log.info(
            f"Extraction complete: total_matches={total_available}, scanned={len(records)}, matched={len(filtered)}, exported={len(final_records)} EU TED notices."
        )
