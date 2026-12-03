# Phase 7D — Word and image extraction

**Status:** Adapters implemented and covered by automated tests. Product acceptance remains pending the Phase 7 exit gate.

## Implementation

- DOCX parsing preserves paragraph/table order, table coordinates, heading context and section header/footer paragraphs. Table rows are split into bounded model batches with header and paragraph context. Candidate lines must cite cells in their assigned focus rows.
- Pillow validates JPEG/PNG decoding and applies byte/pixel ceilings. The original image is sent to the configured multimodal OpenAI Responses model. Original dimensions, color mode and EXIF orientation are retained; pixels are not transformed and OCR is not claimed.
- DOCX and image source links, format, intake role, evidence and issues render in the existing Response Inbox/Document Intelligence workspace. Visual-only fields are `unavailable` for exact-text verification and remain review required.

## Verification

- Focused parser/adapter/provider regression suite: **46 passed** after final image and email recovery changes. Full backend suite: **134 passed**, one Starlette/httpx deprecation warning.
- Frontend TypeScript and Vite production build passed.
- A real configured OpenAI run on the Northstar Word quotation produced 30 line candidates; exact raw prices, currencies and pricing units matched 30/30 against independent synthetic expectations. Citation status included 552 checked and 39 invalid fields; invalid fields remain review required.
- Real vision extraction on the unchanged Juniper rate-card image produced 9 candidate lines in the latest run (expected 10). Seven of nine raw prices matched exact synthetic values; all 227 field citations were unavailable for text verification. The missing row and two ambiguous print values remain for buyer inspection. No OCR or checked-text accuracy is claimed.

## Limits

Word tracked changes, comments, footnotes, text boxes, embedded images and some nested-table layouts can be omitted with a visible processing limitation. Image transcription has no OCR/deskew fallback and requires manual visual verification. A browser UAT could not be performed because port 5174 was not listening during this audit.
