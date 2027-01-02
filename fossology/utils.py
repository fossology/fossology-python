# SPDX-License-Identifier: MIT

import re

_CONTENT_DISPOSITION_FILENAME_PATTERN = re.compile(
    r"(^attachment; filename=)(\"|')?([^\"|';]*)(\"|'$)?"
)


def parse_content_disposition_filename(content_disposition: str) -> str:
    """Extract the filename from a Content-Disposition header."""
    match = _CONTENT_DISPOSITION_FILENAME_PATTERN.match(content_disposition)
    if match is None:
        raise ValueError(
            f"Unable to parse filename from Content-Disposition: {content_disposition}"
        )
    return match.group(3)
