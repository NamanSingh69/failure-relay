"""Everything for scorer version 3 (see "Deviations", 23 Dec 2026, in PROTOCOL.md), written to results/v3. Makes no model calls.

  python -m relay.report_v3                              summary.json, unsure.jsonl, changes.jsonl (against version 2)
  python -m relay.report_v3 blind --levels 3             blind_v3_sheet.md and keys/blind_v3_key.json
  python -m relay.report_v3 compare answers.json         scorer against blind reading (limit 3 of 60)
  python -m relay.report_v3 sheet                        reading_v3_sheet.md (doubtful finals) and keys/reading_v3_key.json
  python -m relay.report_v3 final answers.json           the binding verdict with all checks: reading_v3_final.md and .json

--name NAME and --out FOLDER as in relay.report_v2, whose code this uses. A new sheet avoids the finals of the first blind sheet
and those in results/v3/keys/opened.json, which were read while the scorer was being fixed. Where they have to be used, the key says so.
"""
import sys

from . import adjudicate, report_v2


def main(argv):
    (adjudicate if argv[:1] in (["sheet"], ["final"]) else report_v2).main(argv, "v3")


if __name__ == "__main__":
    main(sys.argv[1:])
