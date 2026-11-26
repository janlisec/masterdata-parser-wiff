from pathlib import Path
from xml.etree import ElementTree

import pytest
from bam_masterdata.logger import logger
from bam_masterdata.metadata.definitions import PropertyTypeAssignment
from bam_masterdata.metadata.entities import CollectionType

from ms_wiff.parser import (
    DEFAULT_PARENT_IDENTIFIER,
    MSWIFFMeasurement,
    MSWIFFParser,
    read_mswiff_measurements,
)


def _write_pair(directory, stem="example", wiff_suffix=".wiff"):
    """Create a WIFF file and its (dummy) scan companion; return both paths."""
    wiff_file = directory / f"{stem}{wiff_suffix}"
    wiff_file.write_bytes(b"test fixture")
    scan_file = directory / f"{stem}{wiff_suffix}.scan"
    scan_file.write_bytes(b"")
    return wiff_file, scan_file


class TestMSWIFFParser:
    def test_parse_creates_one_step_per_measurement(self, tmp_path):
        wiff_file, scan_file = _write_pair(tmp_path)

        def read_measurements(path):
            assert path == wiff_file
            return [
                MSWIFFMeasurement(
                    name="MS_WIFF measurement 1",
                    spreadsheet_xml="<ms-wiff-metadata><scan>1</scan></ms-wiff-metadata>",
                ),
                MSWIFFMeasurement(
                    name="MS_WIFF measurement 2",
                    spreadsheet_xml="<ms-wiff-metadata><scan>2</scan></ms-wiff-metadata>",
                ),
            ]

        parser = MSWIFFParser(measurement_reader=read_measurements)
        collection = CollectionType()
        parser.parse([wiff_file, scan_file], collection, logger)

        assert len(collection.attached_objects) == 2
        objects = list(collection.attached_objects.values())
        assert [obj.name for obj in objects] == [
            "MS_WIFF measurement 1",
            "MS_WIFF measurement 2",
        ]
        assert [obj.notes for obj in objects] == [
            "scan = 1<br>",
            "scan = 2<br>",
        ]
        assert [obj.datasets for obj in objects] == [[], []]
        step_ids = list(collection.attached_objects)
        assert sorted(collection.relationships.values(), key=lambda r: r[1]) == sorted(
            [
                ({"identifier": DEFAULT_PARENT_IDENTIFIER}, step_id)
                for step_id in step_ids
            ],
            key=lambda r: r[1],
        )

    def test_parse_leaves_spreadsheet_property_unset(self, tmp_path):
        """Metadata lives in notes only; pybis save paths mishandle spreadsheets."""
        files = _write_pair(tmp_path)
        parser = MSWIFFParser(
            measurement_reader=lambda path: [
                MSWIFFMeasurement(
                    name="m",
                    spreadsheet_xml="<ms-wiff-metadata><scan>1</scan></ms-wiff-metadata>",
                )
            ]
        )
        collection = CollectionType()
        parser.parse(files, collection, logger)

        obj = next(iter(collection.attached_objects.values()))
        # Unset properties keep their schema definition and are skipped on upload.
        assert isinstance(obj.experimental_step_spreadsheet, PropertyTypeAssignment)

    def test_notes_render_one_escaped_key_value_line_per_field(self, tmp_path):
        files = _write_pair(tmp_path)
        xml = (
            "<ms-wiff-metadata>"
            "<original-filename>A&amp;B.wiff</original-filename>"
            "<acquisition-method>m&lt;1&gt;.dam</acquisition-method>"
            "<instrument />"
            "</ms-wiff-metadata>"
        )
        parser = MSWIFFParser(
            measurement_reader=lambda path: [
                MSWIFFMeasurement(name="m", spreadsheet_xml=xml)
            ]
        )
        collection = CollectionType()
        parser.parse(files, collection, logger)

        notes = next(iter(collection.attached_objects.values())).notes
        assert notes == (
            "original-filename = A&amp;B.wiff<br>"
            "acquisition-method = m&lt;1&gt;.dam<br>"
            "instrument = <br>"
        )

    @staticmethod
    def _parse_one(tmp_path, **parser_kwargs):
        files = _write_pair(tmp_path)
        parser = MSWIFFParser(
            measurement_reader=lambda path: [MSWIFFMeasurement(name="m")],
            **parser_kwargs,
        )
        collection = CollectionType()
        parser.parse(files, collection, logger)
        return collection

    def test_parse_links_configured_parent(self, tmp_path):
        parent = "/OTHER_SPACE/DEVICES/INS.QTOF1"
        collection = self._parse_one(tmp_path, parent_identifier=parent)

        (step_id,) = collection.attached_objects
        assert list(collection.relationships.values()) == [
            ({"identifier": parent}, step_id)
        ]

    def test_parse_without_parent_creates_no_relationship(self, tmp_path):
        collection = self._parse_one(tmp_path, parent_identifier=None)

        assert len(collection.attached_objects) == 1
        assert collection.relationships == {}

    @pytest.mark.parametrize(
        "identifier",
        ["", "INS.MS8186", "/SPACE/INS.MS8186", "/A/B/C/D/E", "/A//C"],
    )
    def test_invalid_parent_identifier_is_rejected(self, identifier):
        with pytest.raises(ValueError, match="parent_identifier"):
            MSWIFFParser(parent_identifier=identifier)

    def test_scan_input_creates_no_object(self, tmp_path):
        wiff_file, scan_file = _write_pair(tmp_path)
        read_paths = []

        def read_measurements(path):
            read_paths.append(path)
            return [MSWIFFMeasurement(name="m")]

        parser = MSWIFFParser(measurement_reader=read_measurements)
        collection = CollectionType()
        # Scan listed first: a folder assignment may order inputs either way.
        parser.parse([scan_file, wiff_file], collection, logger)

        assert read_paths == [wiff_file]
        assert len(collection.attached_objects) == 1

    def test_pairs_match_case_insensitive_extension(self, tmp_path):
        files = _write_pair(tmp_path, stem="Example", wiff_suffix=".WIFF")
        parser = MSWIFFParser(
            measurement_reader=lambda path: [MSWIFFMeasurement(name="m")]
        )
        collection = CollectionType()

        parser.parse(files, collection, logger)

        assert len(collection.attached_objects) == 1

    def test_pairs_are_matched_per_directory(self, tmp_path):
        (tmp_path / "a").mkdir()
        (tmp_path / "b").mkdir()
        wiff_file, _ = _write_pair(tmp_path / "a")
        _, other_scan = _write_pair(tmp_path / "b")
        parser = MSWIFFParser(measurement_reader=lambda path: [])

        with pytest.raises(ValueError) as excinfo:
            parser.parse([wiff_file, other_scan], CollectionType(), logger)

        message = str(excinfo.value)
        assert "WIFF files without their .wiff.scan file: example.wiff" in message
        assert ".wiff.scan files without their WIFF file: example.wiff.scan" in message

    def test_wiff_without_scan_is_rejected(self, tmp_path):
        wiff_file, _ = _write_pair(tmp_path)
        parser = MSWIFFParser(measurement_reader=lambda path: [])

        with pytest.raises(ValueError, match="without their .wiff.scan file: example"):
            parser.parse([wiff_file], CollectionType(), logger)

    def test_scan_without_wiff_is_rejected(self, tmp_path):
        _, scan_file = _write_pair(tmp_path)
        parser = MSWIFFParser(measurement_reader=lambda path: [])

        with pytest.raises(ValueError, match="without their WIFF file: example"):
            parser.parse([scan_file], CollectionType(), logger)

    def test_all_input_problems_are_reported_before_reading(self, tmp_path):
        lonely_wiff, _ = _write_pair(tmp_path, stem="a")
        _, lonely_scan = _write_pair(tmp_path, stem="b")
        good_wiff, good_scan = _write_pair(tmp_path, stem="c")
        other = tmp_path / "notes.txt"
        other.write_text("x")

        def read_measurements(path):
            raise AssertionError("no WIFF may be read when inputs are invalid")

        parser = MSWIFFParser(measurement_reader=read_measurements)
        collection = CollectionType()

        with pytest.raises(ValueError) as excinfo:
            parser.parse(
                [good_wiff, lonely_wiff, other, good_scan, lonely_scan],
                collection,
                logger,
            )

        message = str(excinfo.value)
        assert "unsupported files: notes.txt" in message
        assert "WIFF files without their .wiff.scan file: a.wiff" in message
        assert ".wiff.scan files without their WIFF file: b.wiff.scan" in message
        assert collection.attached_objects == {}

    def test_repository_fixtures_are_complete_pairs(self):
        data = Path("tests/data")
        fixtures = sorted(data.glob("*.wiff")) + sorted(data.glob("*.wiff.scan"))
        parser = MSWIFFParser(
            measurement_reader=lambda path: [MSWIFFMeasurement(name=path.stem)]
        )
        collection = CollectionType()

        parser.parse(fixtures, collection, logger)

        assert len(collection.attached_objects) == 3

    def test_read_lc_mult_sam_fixture(self):
        measurements = list(read_mswiff_measurements("tests/data/LC_mult_sam.wiff"))

        assert len(measurements) == 7
        assert [measurement.name for measurement in measurements] == [
            "ACN_pos_Sample001",
            "ACN_pos_Sample009",
            "ACN_pos_Sample009",
            "ACN_pos_Sample009",
            "ACN_pos_Sample001",
            "ACN_pos_Sample002",
            "ACN_pos_Sample003",
        ]
        assert [measurement.code for measurement in measurements] == [
            "MSW_ACN_POS_SAMPLE_001",
            "MSW_ACN_POS_SAMPLE_002",
            "MSW_ACN_POS_SAMPLE_003",
            "MSW_ACN_POS_SAMPLE_004",
            "MSW_ACN_POS_SAMPLE_005",
            "MSW_ACN_POS_SAMPLE_006",
            "MSW_ACN_POS_SAMPLE_007",
        ]
        metadata = ElementTree.fromstring(measurements[0].spreadsheet_xml)
        assert metadata.findtext("original-filename") == "ACN_pos.wiff"
        assert metadata.findtext("acquisition-method") == "Column_Wash_10min.dam"
        assert metadata.findtext("acquisition-batch") == "New Batch.dab"
        assert metadata.findtext("instrument") == "DW220001802"
