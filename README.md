# MS_WIFF parser

Parser plugin for Sciex mass-spectrometry WIFF files using the
`bam-masterdata` parser interface.

## Current behavior

The parser represents each measurement contained in a WIFF file as one
`ExperimentalStep` object. A single WIFF file may therefore produce one or
many objects. The normalized measurement metadata is stored in the object's
`notes` property as one `key = value` line per field (HTML `<br>` line breaks).
The spreadsheet property is intentionally left empty.

The parser accepts only complete pairs of a WIFF file and its scan file, for
example `LC_mult_sam.wiff` and `LC_mult_sam.wiff.scan` in the same folder. Select
both files (or their folder) in the upload tool. Only the `.wiff` creates
objects; the `.scan` is uploaded together with it. If any WIFF lacks its scan
file, a scan file lacks its WIFF, or another file type is selected, the parser
reports all such files in one error and nothing is uploaded.

The raw files are not attached to the created objects. The upload tool stores
all selected files as one `RAW_DATA` dataset in the target collection. Each
upload run creates a new dataset; re-uploading the same files therefore stores
them again.

The current reader treats a WIFF as a 7-Zip-readable compound container. It
enumerates `SampleSubtree\SampleN` entries and reads only the small
`SampleDABE\CFR_INFO` and `SampleDABE\DATA` records, plus the root
`FileRec_Str`. Embedded UTF-16LE strings provide the original filename,
measurement name, acquisition method, acquisition batch, instrument, and
workstation. The generated object name is
`<original-file-stem>_<measurement-name>`, and the extracted values are stored
as `key = value` lines in `notes`. Each generated object also
gets a stable code based on the original filename and sample number, such as
`MSW_ACN_POS_SAMPLE_001`; this keeps repeated measurement names distinct.

7-Zip must be installed and available as `7z`/`7za` on the host running the
web tool. `MSWIFFParser` still accepts an injected measurement reader for
isolated tests and future reader replacement.

## Development

Create the project environment and install development dependencies:

```powershell
uv venv .venv --python 3.13
uv sync --extra dev --active --python .venv\Scripts\python.exe
```

Run the tests and lint:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check .
```

The package registers the `ms_wiff` entry point in the `bam.parsers` group.
The host web tool discovers installed parser plugins through this entry point.

## Example WIFF files

The repository includes non-confidential WIFF fixtures in `tests/data/` for
parser development and regression tests:

- `LC_one_sam.wiff` - liquid-chromatography WIFF with one sample.
- `LC_mult_sam.wiff` - liquid-chromatography WIFF with multiple samples.
- `DI_mult_sam.wiff` - direct-injection WIFF with multiple samples.
- Each fixture has an empty placeholder `.wiff.scan` companion. Real scan files
  are several hundred MB; the parser only requires the scan file to be present
  and never reads its content.

These binary fixtures are intentionally kept in the repository because the
parser must support files that contain one or many measurements. Add tests
against them when the WIFF reader and metadata mapping are implemented.
