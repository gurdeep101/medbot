# Ingest

**`identify(data) -> media type`** looks at the content, never the file name.

| Input | Result |
|---|---|
| JPEG, PNG, WebP, PDF | the media type |
| HEIC (iPhone default) | `UnsupportedFile`: export as JPEG |
| Empty, over 20 MB (20,000,000 bytes), anything else | `UnsupportedFile` that says what to do |

**`prepare_for_reading(data, media_type) -> (copy, media type)`** makes the copy sent to Claude. For an image: apply the EXIF rotation, convert to RGB, reduce the long edge to 2576 px if it is larger, remove all metadata, save as JPEG at quality 92. Never enlarge. A PDF passes through unchanged. A damaged image raises `UnsupportedFile`.

2576 px is the largest long edge that Claude Opus 5.6 uses. A larger image costs time and adds nothing.

**Storing:** save the original bytes at `files/<sha256>` in the data folder. The name given by the browser is only shown as text, never used as a path. The same file uploaded twice opens the existing document and is not read again.

**Not here:** password removal, cropping, contrast, HEIC conversion. A locked PDF fails in extraction and the document shows "could not be read".
