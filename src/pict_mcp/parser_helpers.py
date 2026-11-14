from __future__ import annotations

import re
from typing import List, Optional
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup


class ParserHelpers:
    """Small, reusable selectors and header parsing helpers for PICT pages."""

    @staticmethod
    def _text(node) -> str:
        return node.get_text(" ", strip=True) if node else ""

    @staticmethod
    def _label_values(soup: BeautifulSoup, label: str) -> List[str]:
        body = soup.get_text("\n", strip=True)
        pattern = rf"(?im)^\s*{re.escape(label)}\s*:\s*(.+?)\s*$"
        return [match.group(1).strip() for match in re.finditer(pattern, body)]

    @staticmethod
    def _label_value(soup: BeautifulSoup, label: str) -> Optional[str]:
        values = ParserHelpers._label_values(soup, label)
        return values[0] if values else None

    @staticmethod
    def _first_match(soup: BeautifulSoup, selectors: List[str]) -> Optional[str]:
        for selector in selectors:
            value = ParserHelpers._text(soup.select_one(selector))
            if value:
                return value
        return None

    @staticmethod
    def _unique(items: List[str]) -> List[str]:
        result = []
        seen = set()
        for item in items:
            value = re.sub(r"\s+", " ", item).strip()
            key = value.casefold()
            if value and key not in seen:
                seen.add(key)
                result.append(value)
        return result

    @staticmethod
    def _header_fallbacks(soup: BeautifulSoup, body: str):
        lines = [line.strip() for line in body.splitlines() if line.strip()]
        h1 = soup.find("h1")
        # Current PICT Live pages append status badges (for example, "Fresh")
        # to this label. Match the stable prefix instead of requiring an exact line.
        header_index = next(
            (
                i
                for i, line in enumerate(lines)
                if re.match(r"^interview\s+experience\b", line, re.I)
            ),
            None,
        )

        author = ParserHelpers._first_match(
            soup, [".author-name", ".candidate-name", "[data-testid='author-name']"]
        )
        profile_author = None
        profile_href = None

        if h1 is not None:
            for anchor in h1.find_all_next("a", href=True):
                href = anchor.get("href", "")
                value = ParserHelpers._text(anchor)
                if not value or value.casefold() in {"profile", "user"}:
                    continue
                if "/profile/" in href or "/user/" in href:
                    profile_author = value
                    profile_href = href
                    break

        if header_index is not None:
            window = lines[header_index + 1 : header_index + 12]
            if not profile_author:
                for value in window:
                    if value:
                        matching_anchor = next(
                            (
                                anchor for anchor in soup.select("a[href*='/profile/'], a[href*='/user/']")
                                if ParserHelpers._text(anchor) == value
                                and ("/profile/" in anchor.get("href", "") or "/user/" in anchor.get("href", ""))
                            ),
                            None,
                        )
                        if matching_anchor is not None:
                            profile_author = value
                            profile_href = matching_anchor.get("href")
                            break
            if not author:
                author = profile_author or (window[0] if window else None)

            if author and author in window:
                start = window.index(author) + 1
                candidates = window[start:]
            elif profile_author and profile_author in window:
                start = window.index(profile_author) + 1
                candidates = window[start:]
            else:
                candidates = window[1:]

            candidates = [
                value for value in candidates
                if value.casefold() not in {"company page", "read story"}
                and not re.search(r"\b[\d,]+\s+reads?\b", value, re.I)
                and not re.search(r"\b[\d,]+\s+min(?:ute)?s?\s+read\b", value, re.I)
                and not re.search(
                    r"\b(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),\s+",
                    value,
                    re.I,
                )
            ]

            company_role_candidates = [
                value for value in candidates if not re.search(r"\b20\d{2}\b", value)
            ]

            header_company = company_role_candidates[0] if company_role_candidates else None
            header_role = company_role_candidates[1] if len(company_role_candidates) > 1 else None

            batch_line = next(
                (value for value in candidates if re.search(r"\b20\d{2}\b", value)),
                None,
            )
            header_batch = None
            header_branch = None
            if batch_line:
                year = re.search(r"\b(20\d{2})\b", batch_line)
                if year:
                    header_batch = year.group(1)
                    branch_value = re.sub(r"\b20\d{2}\b", "", batch_line).strip(" |/-")
                    if branch_value:
                        header_branch = branch_value

            company = header_company or ParserHelpers._label_value(soup, "Company")
            role = header_role or ParserHelpers._label_value(soup, "Role")
            branch = header_branch or ParserHelpers._label_value(soup, "Branch")
            batch = (
                header_batch
                or ParserHelpers._label_value(soup, "Batch")
                or ParserHelpers._label_value(soup, "Batch/Year of Graduation")
            )
        else:
            company = ParserHelpers._label_value(soup, "Company")
            role = ParserHelpers._label_value(soup, "Role")
            branch = ParserHelpers._label_value(soup, "Branch")
            batch = (
                ParserHelpers._label_value(soup, "Batch")
                or ParserHelpers._label_value(soup, "Batch/Year of Graduation")
            )

        mode = ParserHelpers._label_value(soup, "Mode")
        location = ParserHelpers._label_value(soup, "Location")
        return company, role, branch, batch, mode, location, author, profile_href

