import html
import ntpath
import re
import shutil
import subprocess
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

try:  # bam-masterdata >= 0.18: openBIS types moved to the versioned v0 model
    from bam_masterdata.datamodel.v0.object_types import ExperimentalStep
except ModuleNotFoundError:  # bam-masterdata <= 0.15 (locked by openbis-upload-helper)
    from bam_masterdata.datamodel.object_types import ExperimentalStep
from bam_masterdata.parsing import AbstractParser


@dataclass(frozen=True)
class MSWIFFMeasurement:
    """Normalized metadata for one measurement contained in a WIFF file."""

    name: str
    spreadsheet_xml: str = "<ms-wiff-metadata />"
    code: str | None = None
    start_date: datetime | None = None
    end_date: datetime | None = None
    operator: str | None = None


MeasurementReader = Callable[[Path], Iterable[MSWIFFMeasurement]]


def _seven_zip_executable() -> str:
    executable = shutil.which("7z") or shutil.which("7za")
    if executable is None:
        for candidate in (
            Path(r"C:\Program Files\7-Zip\7z.exe"),
            Path(r"C:\Program Files (x86)\7-Zip\7z.exe"),
        ):
            if candidate.is_file():
                return str(candidate)
        raise RuntimeError("7-Zip is required to read MS_WIFF files but was not found.")
    return executable


def _read_wiff_member(wiff_path: Path, member: str) -> bytes:
    result = subprocess.run(
        [_seven_zip_executable(), "e", "-so", str(wiff_path), member],
        check=False,
        capture_output=True,
    )
    if result.returncode != 0:
        raise ValueError(
            f"Could not read {member!r} from WIFF file {wiff_path}: "
            f"{result.stderr.decode(errors='replace').strip()}"
        )
    return result.stdout


def _readable_strings(data: bytes) -> list[str]:
    decoded = data.decode("utf-16le", errors="ignore")
    return re.findall(r"[ -~]{3,}", decoded)


def _sample_numbers(wiff_path: Path) -> list[int]:
    result = subprocess.run(
        [_seven_zip_executable(), "l", "-slt", str(wiff_path)],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        raise ValueError(
            f"Could not list WIFF file {wiff_path}: {result.stderr.strip()}"
        )
    pattern = re.compile(r"^Path = SampleSubtree\\Sample(\d+)$", re.MULTILINE)
    return sorted({int(match.group(1)) for match in pattern.finditer(result.stdout)})


def _metadata_xml(
    *,
    original_filename: str,
    measurement_name: str,
    acquisition_method: str | None,
    acquisition_batch: str | None,
    instrument: str | None,
    workstation: str | None,
) -> str:
    root = ElementTree.Element("ms-wiff-metadata")
    values = {
        "original-filename": original_filename,
        "measurement-name": measurement_name,
        "acquisition-method": acquisition_method,
        "acquisition-batch": acquisition_batch,
        "instrument": instrument,
        "workstation": workstation,
    }
    for tag, value in values.items():
        if value:
            ElementTree.SubElement(root, tag).text = value
    return ElementTree.tostring(root, encoding="unicode")


def _metadata_notes(metadata_xml: str) -> str:
    """Render metadata as one ``key = value`` line per field for NOTES.

    NOTES is a MULTILINE_VARCHAR shown by the ELN as rich text (HTML), where
    raw XML tags are dropped and plain newlines collapse. Each pair therefore
    ends with an HTML ``<br>`` line break and has escaped content.
    """
    metadata = ElementTree.fromstring(metadata_xml)
    return "".join(
        f"{html.escape(child.tag)} = {html.escape(child.text or '')}<br>"
        for child in metadata
    )


def _object_code(filename_stem: str, sample_number: int) -> str:
    normalized_stem = re.sub(r"[^A-Za-z0-9]+", "_", filename_stem).strip("_")
    return f"MSW_{normalized_stem.upper()}_SAMPLE_{sample_number:03d}"


def read_mswiff_measurements(wiff_path: Path) -> Iterable[MSWIFFMeasurement]:
    """Extract one normalized measurement from each WIFF sample subtree."""

    wiff_path = Path(wiff_path)
    file_strings = _readable_strings(_read_wiff_member(wiff_path, "FileRec_Str"))
    original_path = next(
        (value for value in file_strings if re.search(r"(?i)\.wiff$", value)),
        None,
    )
    if original_path is None:
        raise ValueError(f"Original WIFF filename not found in {wiff_path}.")
    original_filename = ntpath.basename(original_path)
    filename_stem = ntpath.splitext(original_filename)[0]

    for sample_number in _sample_numbers(wiff_path):
        prefix = f"SampleSubtree\\Sample{sample_number}\\SampleDABE"
        cfr_strings = _readable_strings(
            _read_wiff_member(wiff_path, f"{prefix}\\CFR_INFO")
        )
        data_strings = _readable_strings(
            _read_wiff_member(wiff_path, f"{prefix}\\DATA")
        )
        if not data_strings:
            raise ValueError(
                f"Measurement name not found for Sample{sample_number} "
                f"in WIFF file {wiff_path}."
            )

        paths = [
            path
            for value in cfr_strings
            for path in re.findall(
                r"[A-Za-z]:\\.*?\\([^\\]+?\.(?:dam|dab|bat))",
                value,
                re.IGNORECASE,
            )
        ]
        method = next(
            (ntpath.basename(path) for path in paths if path.lower().endswith(".dam")),
            None,
        )
        batch = next(
            (
                ntpath.basename(path)
                for path in paths
                if path.lower().endswith((".dab", ".bat"))
            ),
            None,
        )
        device_match = next(
            (re.search(r"\$([^\\$]+)\\(DW\d+)", value) for value in cfr_strings),
            None,
        )
        instrument = device_match.group(2) if device_match else None
        workstation = device_match.group(1) if device_match else None
        measurement_name = data_strings[0]
        full_name = f"{filename_stem}_{measurement_name}"
        yield MSWIFFMeasurement(
            name=full_name,
            spreadsheet_xml=_metadata_xml(
                original_filename=original_filename,
                measurement_name=measurement_name,
                acquisition_method=method,
                acquisition_batch=batch,
                instrument=instrument,
                workstation=workstation,
            ),
            code=_object_code(filename_stem, sample_number),
        )


DEFAULT_PARENT_IDENTIFIER = "/1.7_EQUIPMENT/MEASUREMENT/INS.MS22981"
"""openBIS object linked as parent of every created step (playground device)."""


def _validate_parent_identifier(identifier: str | None) -> str | None:
    """Accept ``None`` (no parent) or an openBIS object path.

    Uses the same rule as bam-masterdata's OBJECT paths:
    ``/<space>/<project>/<object>`` or ``/<space>/<project>/<collection>/<object>``.
    """
    if identifier is None:
        return None
    parts = identifier.strip("/").split("/") if identifier.startswith("/") else []
    if len(parts) not in (3, 4) or not all(parts):
        raise ValueError(
            "parent_identifier must be an openBIS object path like "
            f"'/<space>/<project>/<object>', got {identifier!r}"
        )
    return identifier


def _paired_inputs(files: Iterable[str | Path]) -> list[tuple[Path, Path]]:
    """Validate inputs as ``X.wiff`` / ``X.wiff.scan`` pairs.

    Pairs are matched within the same directory, ignoring the case of the
    extension. Every problem is collected and reported in one error so the
    user can fix the selection in one go. Returns ``(wiff, scan)`` tuples in
    input order of the WIFF files.
    """
    wiffs: dict[tuple[Path, str], Path] = {}
    scans: dict[tuple[Path, str], Path] = {}
    unsupported: list[str] = []
    for file_path in files:
        path = Path(file_path)
        name = path.name.lower()
        if name.endswith(".wiff.scan"):
            scans[(path.parent, name[: -len(".scan")])] = path
        elif name.endswith(".wiff"):
            wiffs[(path.parent, name)] = path
        else:
            unsupported.append(path.name)

    problems = []
    if unsupported:
        problems.append(f"unsupported files: {', '.join(sorted(unsupported))}")
    missing_scan = [p.name for key, p in wiffs.items() if key not in scans]
    if missing_scan:
        problems.append(
            "WIFF files without their .wiff.scan file: "
            + ", ".join(sorted(missing_scan))
        )
    missing_wiff = [p.name for key, p in scans.items() if key not in wiffs]
    if missing_wiff:
        problems.append(
            ".wiff.scan files without their WIFF file: "
            + ", ".join(sorted(missing_wiff))
        )
    if problems:
        raise ValueError(
            "MSWIFFParser requires complete X.wiff / X.wiff.scan pairs; "
            + "; ".join(problems)
            + ". Nothing was uploaded."
        )
    return [(path, scans[key]) for key, path in wiffs.items()]


class MSWIFFParser(AbstractParser):
    """Create one ExperimentalStep for each measurement in a WIFF file.

    Inputs must be complete ``X.wiff`` / ``X.wiff.scan`` pairs; a WIFF is
    worthless without its scan data. Only the ``.wiff`` is read and creates
    objects; the ``.scan`` is accepted as companion so the host uploads it
    with the WIFF. Unpaired or unsupported inputs abort parsing before any
    object is created.
    """

    def __init__(
        self,
        measurement_reader: MeasurementReader | None = None,
        parent_identifier: str | None = DEFAULT_PARENT_IDENTIFIER,
    ):
        self._measurement_reader = measurement_reader or read_mswiff_measurements
        self._parent_identifier = _validate_parent_identifier(parent_identifier)

    def parse(self, files, collection, logger):
        for path, scan_path in _paired_inputs(files):
            logger.info(
                "Accepted WIFF/scan pair; the scan file creates no object.",
                wiff_file=str(path),
                scan_file=str(scan_path),
            )
            measurements = list(self._measurement_reader(path))
            logger.info(
                "Parsed WIFF file.",
                file_path=str(path),
                measurement_count=len(measurements),
            )

            for measurement in measurements:
                properties = {
                    "name": measurement.name,
                    "notes": _metadata_notes(measurement.spreadsheet_xml),
                }
                if measurement.code is not None:
                    properties["code"] = measurement.code
                if measurement.start_date is not None:
                    properties["start_date"] = measurement.start_date
                if measurement.end_date is not None:
                    properties["end_date"] = measurement.end_date
                if measurement.operator is not None:
                    properties["operator"] = measurement.operator
                step_id = collection.add(ExperimentalStep(**properties))
                if self._parent_identifier is not None:
                    collection.add_relationship(
                        {"identifier": self._parent_identifier}, step_id
                    )
