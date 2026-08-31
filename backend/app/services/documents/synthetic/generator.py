"""Synthetic corpus generator - the data science foundation.

Generates establishments with wage registers, attendance registers and EPF
statements rendered as realistic PNG page images (PIL), plus per-page ground
truth sidecars (``*.gt.json``) that the mock OCR provider reads. Injected
defects are recorded as labels in ``data/golden/labels.json`` so every
detector's precision/recall/F1 is exactly measurable.

Deterministic: seeded RNG -> identical corpus on every run.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from app.core.config import get_settings
from app.core.providers.mock import DeterministicRandom
from app.services.documents.synthetic.defects import DefectLabel, EstablishmentSpec
from app.services.documents.synthetic.names import (
    DISTRICTS,
    SECTORS,
    WAGE_PERIOD_LABELS,
    WAGE_PERIODS,
    employee_code,
    make_employee_name,
    make_establishment_name,
)

PAGE_W, PAGE_H = 1240, 900
MARGIN = 60
ROW_H = 34
GREEN = (35, 82, 45)
DARK = (24, 28, 32)
PAPER = (252, 250, 244)
INK = (24, 24, 24)
FAINT = (140, 140, 140)

FONT_PATHS = [
    "C:/Windows/Fonts/consola.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in FONT_PATHS:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


@dataclass
class GtLine:
    text: str
    bbox: list[int]
    kind: str = "row"
    conf: float = 0.97


@dataclass
class PageArtifact:
    doc_type: str
    period: str
    image: Image.Image
    gt: dict


@dataclass
class EstablishmentCorpus:
    spec: EstablishmentSpec
    employees: list[dict[str, Any]]
    pages: list[PageArtifact] = field(default_factory=list)
    licence: dict = field(default_factory=dict)
    # injected-defect carriers (see _inject_defects)
    missing_from_wage: list[str] = field(default_factory=list)
    skip_attendance: bool = False
    repeated_missing_field: str = ""
    duplicate_row: str = ""


def _columns_for(doc_type: str) -> list[str]:
    if doc_type == "wage_register":
        return ["EMP_ID", "NAME", "DAYS_PAID", "GROSS", "DEDUCTIONS", "NET"]
    if doc_type == "attendance_register":
        return ["EMP_ID", "NAME", "MONTH", "DAYS_PRESENT"]
    if doc_type == "epf_statement":
        return ["EMP_ID", "NAME", "WAGE_BASE", "EPF_CONTRIB"]
    return []


class RegisterRenderer:
    """Renders register tables onto paper-like pages, emitting GT sidecars."""

    def __init__(self) -> None:
        self.font = _load_font(18)
        self.bold = _load_font(20)
        self.small = _load_font(14)

    def render_table_page(
        self,
        title: str,
        subtitle: str,
        columns: list[str],
        rows: list[list[str]],
        page_no: int,
        total_pages: int,
    ) -> PageArtifact:
        img = Image.new("RGB", (PAGE_W, PAGE_H), PAPER)
        draw = ImageDraw.Draw(img)

        draw.rectangle([0, 0, PAGE_W - 1, PAGE_H - 1], outline=DARK, width=2)
        draw.rectangle([MARGIN - 10, MARGIN - 10, PAGE_W - MARGIN + 10, PAGE_H - MARGIN + 10],
                       outline=GREEN, width=3)

        gt_lines: list[GtLine] = []

        y = MARGIN
        bbox = draw.textbbox((MARGIN, y), title, font=self.bold)
        draw.text((MARGIN, y), title, fill=GREEN, font=self.bold)
        gt_lines.append(GtLine(title, [int(MARGIN), int(y), int(bbox[2]), int(bbox[3])], "title", 0.99))
        y += 34

        bbox = draw.textbbox((MARGIN, y), subtitle, font=self.small)
        draw.text((MARGIN, y), subtitle, fill=INK, font=self.small)
        gt_lines.append(GtLine(subtitle, [int(MARGIN), int(y), int(bbox[2]), int(bbox[3])], "meta", 0.98))
        y += 44

        n = len(columns)
        table_w = PAGE_W - 2 * MARGIN
        col_w = [table_w * w for w in ([0.10, 0.38, 0.14, 0.14, 0.12, 0.12][:n])]
        col_w[-1] = table_w - sum(col_w[:-1])
        xs: list[int] = [MARGIN]
        for w in col_w[:-1]:
            xs.append(int(xs[-1] + w))

        # header row
        draw.rectangle([MARGIN, y, MARGIN + table_w, y + ROW_H], fill=(226, 232, 214))
        for x, col in zip(xs, columns, strict=True):
            draw.text((x + 8, y + 8), col, fill=DARK, font=self.font)
        header_text = "|".join(columns)
        gt_lines.append(GtLine(header_text, [int(MARGIN), int(y), int(MARGIN + table_w), int(y + ROW_H)], "header", 0.98))
        y += ROW_H

        # data rows
        for row in rows:
            row_top = y
            for x, cell in zip(xs, row, strict=True):
                draw.text((x + 8, y + 8), cell, fill=INK, font=self.font)
            draw.line([MARGIN, y, MARGIN + table_w, y], fill=(200, 200, 200), width=1)
            row_bbox = [int(MARGIN), int(row_top), int(MARGIN + table_w), int(y + ROW_H)]
            gt_lines.append(GtLine("|".join(row), row_bbox, "row", 0.97))
            y += ROW_H
            if y > PAGE_H - MARGIN - 30:
                break

        # grid lines + footer
        for x in xs[1:]:
            draw.line([x, MARGIN + 78, x, min(y, PAGE_H - MARGIN)], fill=(210, 210, 210), width=1)
        footer = f"Page {page_no} of {total_pages}"
        draw.text((MARGIN, PAGE_H - MARGIN + 10), footer, fill=FAINT, font=self.small)
        footer_bbox = [int(MARGIN), int(PAGE_H - MARGIN + 10), int(PAGE_W - MARGIN), int(PAGE_H - 10)]
        gt_lines.append(GtLine(footer, footer_bbox, "footer", 0.99))

        return PageArtifact(
            doc_type="",
            period="",
            image=img,
            gt={
                "page_size": [PAGE_W, PAGE_H],
                "lines": [ln.__dict__ for ln in gt_lines],
            },
        )


class LicenceRenderer:
    def render(self, spec: EstablishmentSpec, licence: dict) -> PageArtifact:
        renderer = RegisterRenderer()
        lines: list[list[str]] = [
            [f"{'LICENCE NO':<16}:", licence["licence_no"]],
            [f"{'ESTABLISHMENT':<16}:", spec.name],
            [f"{'VALID UPTO':<16}:", licence["valid_till"]],
            [f"{'MAX WORKERS':<16}:", str(licence["max_workers"])],
        ]
        page = renderer.render_table_page(
            title="REGISTRATION AND LICENCE CERTIFICATE",
            subtitle=f"District: {spec.district} | State: {spec.state}",
            columns=["FIELD", "VALUE"],
            rows=lines,
            page_no=1,
            total_pages=1,
        )
        page.gt["doc_type"] = "licence"
        return page


def _generate_clean_state(spec: EstablishmentSpec, rng: DeterministicRandom) -> EstablishmentCorpus:
    employees: list[dict[str, Any]] = []
    for i in range(1, spec.employee_count + 1):
        base_wage = 14000 + rng.randint(0, 12000)
        # EPF wage base = ~3 months of wage base (kept >= 50% of gross, see RULE-EPF-02)
        employees.append(
            {
                "emp_id": employee_code(i),
                "name": make_employee_name(rng),
                "base_wage": base_wage,
                "epf_wage_base": int(base_wage * 2.4),
                "days": {},        # days paid (wage register)
                "days_present": {},  # days present (attendance register)
            }
        )
    corpus = EstablishmentCorpus(spec=spec, employees=employees)
    for emp in employees:
        for period in WAGE_PERIODS:
            paid = rng.randint(20, 27)
            emp["days"][period] = paid
            emp["days_present"][period] = paid  # consistent by default
    return corpus


def _inject_defects(corpus: EstablishmentCorpus, rng: DeterministicRandom) -> None:
    spec = corpus.spec
    labels: list[DefectLabel] = spec.labels

    if spec.tier == "clean":
        return

    if spec.tier in ("missing_record", "high_risk"):
        # wage register drops 2 employees (absent from wage rows entirely)
        drop = [corpus.employees[0]["emp_id"], corpus.employees[1]["emp_id"]]
        corpus.missing_from_wage = drop
        labels.append(
            DefectLabel("missing_record", "wage_register", "", f"employees {drop}", "cross_doc_mismatch")
        )

    if spec.tier in ("cross_doc_mismatch", "high_risk"):
        for i in (2, 3, 4):
            emp = corpus.employees[i]
            for period in WAGE_PERIODS:
                # attendance shows FEWER days than wages paid -> cross-doc mismatch
                emp["days_present"][period] = max(10, emp["days"][period] - 8)
            labels.append(
                DefectLabel(
                    "days_mismatch", emp["emp_id"], "", "days paid exceeds days present", "cross_doc_mismatch"
                )
            )

    if spec.tier in ("high_risk",):
        for i in (5, 6):
            emp = corpus.employees[i]
            emp["epf_wage_base"] = int(emp["base_wage"] * 0.6)
            labels.append(
                DefectLabel(
                    "epf_base_low", emp["emp_id"], "", "EPF wage base < 50% of gross wage", "numeric_inconsistency"
                )
            )

    if spec.tier in ("repeated_issue", "high_risk"):
        # blank deductions cell in every wage period -> repeated missing field
        target = corpus.employees[7]["emp_id"]
        corpus.repeated_missing_field = target
        labels.append(
            DefectLabel("missing_field", target, "", "blank DEDUCTIONS cell in all 3 wage periods", "missing_field")
        )

    if spec.tier == "high_risk":
        # duplicate row on page 1 of the first wage period
        corpus.duplicate_row = corpus.employees[8]["emp_id"]
        labels.append(
            DefectLabel("duplicate_record", corpus.employees[8]["emp_id"], "", "duplicate wage row", "duplicate_record")
        )
        # expired licence
        corpus.licence["valid_till"] = "2019-12-31"
        labels.append(
            DefectLabel("date_inconsistency", "licence", "", "licence expired 2019-12-31", "date_inconsistency")
        )

    if spec.tier == "missing_record":
        # also: attendance register entirely absent
        corpus.skip_attendance = True
        labels.append(
            DefectLabel("missing_document", "attendance_register", "", "attendance register not produced", "missing_document")
        )


def generate_establishment(spec: EstablishmentSpec, seed: int) -> EstablishmentCorpus:
    rng = DeterministicRandom(seed)
    corpus = _generate_clean_state(spec, rng)
    corpus.licence = {
        "licence_no": f"LC/{spec.code[-4:]}/{2020 + rng.randint(0, 3)}",
        "valid_till": f"{2026 + rng.randint(0, 3)}-06-30",
        "max_workers": spec.employee_count + rng.randint(5, 30),
    }
    _inject_defects(corpus, rng)
    if spec.tier == "low_confidence":
        spec.noise_pct = 18
    corpus.spec = spec
    return corpus


def build_pages(corpus: EstablishmentCorpus) -> list[PageArtifact]:
    """Render all register pages for an establishment from its (defected) state."""
    renderer = RegisterRenderer()
    spec = corpus.spec
    pages: list[PageArtifact] = []
    skip_attendance = getattr(corpus, "skip_attendance", False)
    missing_from_wage = set(getattr(corpus, "missing_from_wage", []))
    repeated_missing = getattr(corpus, "repeated_missing_field", None)
    duplicate_row = getattr(corpus, "duplicate_row", None)

    def wage_rows(period: str) -> tuple[list[list[str]], dict[str, dict]]:
        rows = []
        row_cells = {}
        for emp in corpus.employees:
            if emp["emp_id"] in missing_from_wage:
                continue
            days = emp["days"][period]
            gross = emp["base_wage"] * days // 26
            ded = int(gross * 0.12)
            if repeated_missing == emp["emp_id"]:
                ded_str = ""
            else:
                ded_str = str(ded)
            net = gross - ded if ded_str else gross - int(gross * 0.12)
            if not ded_str:
                net = gross  # blank ded -> net equals gross (mismatch vs rule)
            rows.append([emp["emp_id"], emp["name"], str(days), str(gross), ded_str, str(net)])
            row_cells[emp["emp_id"]] = {
                "emp_id": emp["emp_id"],
                "name": emp["name"],
                "days_paid": days,
                "gross": gross,
                "deductions": ded,
                "net": net,
                "deductions_blank": ded_str == "",
            }
        if duplicate_row and period == WAGE_PERIODS[0]:
            for row in rows:
                if row[0] == duplicate_row:
                    rows.append(list(row))
                    row_cells.setdefault(f"{duplicate_row}#dup", dict(row_cells[duplicate_row]))
                    break
        return rows, row_cells

    for period in WAGE_PERIODS:
        rows, cells = wage_rows(period)
        page = renderer.render_table_page(
            title=f"WAGE REGISTER - {spec.name}",
            subtitle=f"Wage Period: {WAGE_PERIOD_LABELS[period]} | District: {spec.district} | Code: {spec.code}",
            columns=_columns_for("wage_register"),
            rows=rows,
            page_no=WAGE_PERIODS.index(period) + 1,
            total_pages=len(WAGE_PERIODS),
        )
        page.doc_type = "wage_register"
        page.period = period
        page.gt["doc_type"] = "wage_register"
        page.gt["period"] = period
        page.gt["expected_doc_type"] = "wage_register"
        pages.append(page)

    if not skip_attendance:
        for period in WAGE_PERIODS:
            rows = [
                [emp["emp_id"], emp["name"], WAGE_PERIOD_LABELS[period], str(emp["days_present"][period])]
                for emp in corpus.employees
            ]
            page = renderer.render_table_page(
                title=f"ATTENDANCE REGISTER - {spec.name}",
                subtitle=f"Month: {WAGE_PERIOD_LABELS[period]} | District: {spec.district} | Code: {spec.code}",
                columns=_columns_for("attendance_register"),
                rows=rows,
                page_no=WAGE_PERIODS.index(period) + 1,
                total_pages=len(WAGE_PERIODS),
            )
            page.doc_type = "attendance_register"
            page.period = period
            page.gt["doc_type"] = "attendance_register"
            page.gt["period"] = period
            page.gt["expected_doc_type"] = "attendance_register"
            pages.append(page)

    rows = [
        [emp["emp_id"], emp["name"], str(emp["epf_wage_base"]), str(int(emp["epf_wage_base"] * 0.12))]
        for emp in corpus.employees
    ]
    page = renderer.render_table_page(
        title=f"EPF CONTRIBUTION STATEMENT - {spec.name}",
        subtitle=f"Period: Q1 2025 | UAN Range: 1010xxxxxx | Code: {spec.code}",
        columns=_columns_for("epf_statement"),
        rows=rows,
        page_no=1,
        total_pages=1,
    )
    page.doc_type = "epf_statement"
    page.period = "2025-Q1"
    page.gt["doc_type"] = "epf_statement"
    page.gt["period"] = "2025-Q1"
    page.gt["expected_doc_type"] = "epf_statement"
    pages.append(page)

    licence = LicenceRenderer().render(spec, corpus.licence)
    licence.doc_type = "licence"
    licence.period = ""
    pages.append(licence)
    return pages


def write_corpus(corpus: EstablishmentCorpus, out_root: Path) -> list[dict]:
    """Write page PNGs + GT sidecars to storage; return page descriptors."""
    descriptors = []
    est_dir = out_root / corpus.spec.code
    est_dir.mkdir(parents=True, exist_ok=True)
    pages = build_pages(corpus)
    doc_groups: dict[str, list[PageArtifact]] = {}
    for page in pages:
        doc_groups.setdefault(page.doc_type, []).append(page)

    for doc_type, doc_pages in doc_groups.items():
        for idx, page in enumerate(doc_pages, start=1):
            rel = f"{corpus.spec.code}/{doc_type}_p{idx}.png"
            image_path = out_root / rel
            page.image.save(image_path, format="PNG")
            # sidecar convention: <image-key>.gt.json (MockOCR reads this)
            gt_rel = f"{corpus.spec.code}/{doc_type}_p{idx}.png.gt.json"
            (out_root / gt_rel).write_text(
                json.dumps(page.gt, indent=1), encoding="utf-8"
            )
            descriptors.append(
                {
                    "doc_type": doc_type,
                    "period": page.period,
                    "image_key": rel,
                    "gt_key": gt_rel,
                    "page_number": idx,
                    "noise_pct": corpus.spec.noise_pct,
                }
            )
    return descriptors


# ------------------------------------------------------------------
# Corpus spec builder (80 establishments: 12 golden named + 68 random)
# ------------------------------------------------------------------

GOLDEN_TIERS: list[tuple[str, str, str]] = [
    ("EST-0001", "clean", "Sri Bharat Textiles Pvt Ltd"),
    ("EST-0002", "clean", "Shree Coimbatore Engineering Works"),
    ("EST-0003", "low_confidence", "Om Kanpur Agro Industries"),
    ("EST-0004", "low_confidence", "Metro Kolhapur Polymers"),
    ("EST-0005", "missing_record", "Sunrise Indore Packaging Pvt Ltd"),
    ("EST-0006", "missing_record", "National Vijayawada Leather Works"),
    ("EST-0007", "cross_doc_mismatch", "Prime Surat Garments Enterprises"),
    ("EST-0008", "cross_doc_mismatch", "Royal Ludhiana Auto Components"),
    ("EST-0009", "repeated_issue", "Ganesh Mysuru Electronics Ltd"),
    ("EST-0010", "repeated_issue", "Hind Jaipur Food Processing"),
    ("EST-0011", "high_risk", "Shrama Dasha Constructions Pvt Ltd"),
    ("EST-0012", "high_risk", "Bharat Steel & Chemicals Enterprises"),
]

TIER_WEIGHTS: list[tuple[str, int]] = [
    ("clean", 30), ("low_confidence", 10), ("missing_record", 15),
    ("cross_doc_mismatch", 20), ("repeated_issue", 10), ("high_risk", 15),
]


def build_specs(total_random: int = 68) -> list[EstablishmentSpec]:
    rng = DeterministicRandom(20250101)
    specs: list[EstablishmentSpec] = []
    for code, tier, name in GOLDEN_TIERS:
        district, state = DISTRICTS[rng.randint(0, len(DISTRICTS) - 1)]
        specs.append(
            EstablishmentSpec(
                code=code, tier=tier, name=name, district=district, state=state,
                sector=SECTORS[rng.randint(0, len(SECTORS) - 1)],
                employee_count=12,
            )
        )
    for i in range(len(GOLDEN_TIERS) + 1, len(GOLDEN_TIERS) + 1 + total_random):
        roll = rng.randint(0, 99)
        acc = 0
        tier = "clean"
        for t, w in TIER_WEIGHTS:
            acc += w
            if roll < acc:
                tier = t
                break
        specs.append(
            EstablishmentSpec(
                code=f"EST-{i:04d}", tier=tier,
                name=make_establishment_name(rng, i),
                district=DISTRICTS[rng.randint(0, len(DISTRICTS) - 1)][0],
                state=DISTRICTS[rng.randint(0, len(DISTRICTS) - 1)][1],
                sector=SECTORS[rng.randint(0, len(SECTORS) - 1)],
                employee_count=12,
            )
        )
    return specs


def generate_corpus(out_root: Path | None = None, total_random: int = 68) -> dict:
    """Generate the full synthetic corpus + labels file. Returns summary dict."""
    settings = get_settings()
    root = out_root or (Path(settings.golden_path) / "corpus")
    root.mkdir(parents=True, exist_ok=True)

    all_descriptors: dict[str, list[dict]] = {}
    labels_out: dict[str, dict] = {}
    specs = build_specs(total_random)

    for idx, spec in enumerate(specs):
        seed = 7777 + idx * 131
        corpus = generate_establishment(spec, seed)
        descriptors = write_corpus(corpus, root)
        all_descriptors[spec.code] = descriptors
        labels_out[spec.code] = {
            "tier": spec.tier,
            "name": spec.name,
            "noise_pct": spec.noise_pct,
            "high_risk": spec.tier == "high_risk",
            "labels": [
                {
                    "defect_type": lb.defect_type,
                    "entity": lb.entity,
                    "period": lb.period,
                    "detail": lb.detail,
                    "expected_detector": lb.expected_detector,
                }
                for lb in spec.labels
            ],
            "employees": [
                {
                    "emp_id": e["emp_id"],
                    "name": e["name"],
                    "base_wage": e["base_wage"],
                    "epf_wage_base": e["epf_wage_base"],
                    "days": e["days"],
                }
                for e in corpus.employees
            ],
            "licence": corpus.licence,
        }

    labels_path = Path(settings.golden_path) / "labels.json"
    labels_path.parent.mkdir(parents=True, exist_ok=True)
    labels_path.write_text(json.dumps(labels_out, indent=1), encoding="utf-8")

    return {
        "establishments": len(specs),
        "pages": sum(len(v) for v in all_descriptors.values()),
        "labels_total": sum(len(v["labels"]) for v in labels_out.values()),
        "out_root": str(root),
        "labels_path": str(labels_path),
        "tiers": {t: sum(1 for s in specs if s.tier == t) for t, _ in TIER_WEIGHTS},
    }
