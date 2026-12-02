# Synthetic Source Documents

The [buyer requirements workbook](buyer_requirements/SYN-BUYER-30_requirements.xlsx) contains the 30 canonical buyer items from `build_line_items()`, including buyer quantities, units, and technical specifications. It contains no quoted prices. From `backend`, run `python -m scripts.generate_buyer_workbook` to regenerate this fixture without updating the database.

The `source_documents/` directory contains generated, fictional supplier response files for document-ingestion development and testing.

- These are not real supplier quotes, real certifications, or buyer-approved procurement evidence.
- The five quote files cover XLSX, PDF, DOCX, a photographed/altered rate-card image, and unstructured email.
- Each supplier also has a generated questionnaire response, a synthetic capability note, and a certificate-style demonstration artifact explicitly marked **not valid**.
- The application/runtime extraction service may read source documents only through its normal submission/upload path. It must not read test ground truth.
- Phase 6 checks the issued demo's buyer requirements against `phase6-demo-requirements.sha256` before replaying the five fixed responses. The digest covers scope, line items, quantities, technical and delivery requirements, currencies, commercial terms, and questionnaire. A new response deadline alone does not alter the fixture basis. Manual intake remains available for other RFxs.
- Rebuild the documents with `python -m scripts.generate_demo_data` from the backend directory.
- Resetting the database does not delete or regenerate this directory.

The generator is byte-reproducible and writes the files here. The ground-truth oracle is kept separately under `backend/tests/fixtures/ground_truth/`.
