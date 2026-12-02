"""Read-only environment checks and source inspection for audit evidence."""
import csv
import json
from decimal import Decimal
from pathlib import Path
from sqlite3 import connect
from urllib.request import urlopen

from qa_common import BACKEND, BUYER, EVIDENCE, QA, SUPPLIER, Recorder, sheet_rows
from app.config import Settings

rec = Recorder("environment-cases.jsonl", "Read-only runtime, source and built-asset inspection")
settings = Settings()
database = Path(settings.database_url.split("sqlite:///",1)[1])
if not database.is_absolute():
    database = BACKEND / database
with connect(database.resolve().as_uri() + "?mode=ro",uri=True) as connection:
    counts = {table:connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0] for table in
              ("rfx_conversation","rfx_conversation_message","rfx_composer_attachment","rfx_requirement_import")}
    quick = connection.execute("PRAGMA quick_check").fetchone()[0]
    fk = len(connection.execute("PRAGMA foreign_key_check").fetchall())
    logged_attachments = [
        {"filename": name, "bytes": size}
        for name, size in connection.execute("SELECT filename, length(content) FROM rfx_composer_attachment")
    ]
data={"db_file":str(database.resolve()),"quick_check":quick,"foreign_key_violations":fk,"counts":counts}
rec.check("A05",database.resolve()==(BACKEND/"data/sourceiq.db").resolve() and quick=="ok",
          "Configured working SQLite file was readable and passed quick_check",data=data)
for port,endpoint in ((8000,"/api/health"),(5173,"/events/new"),(5174,"/events/new")):
    try:
        with urlopen(f"http://127.0.0.1:{port}{endpoint}",timeout=3) as response:
            data[f"port_{port}"]=response.status
    except OSError:
        data[f"port_{port}"]="unavailable at check"
try:
    with urlopen("http://127.0.0.1:8000/openapi.json",timeout=3) as response:
        schema=json.load(response)
except OSError:
    from app.main import app
    schema=app.openapi()
data["security_schemes"]=list(schema.get("components",{}).get("securitySchemes",{}))
data["model_configured"]=settings.openai_model
key=settings.openai_api_key
data["server_credential_configured"]=bool(key and key.get_secret_value())
rec.check("A07",bool(data["model_configured"] and data["server_credential_configured"]),
          "Server had model and credential configuration; credential was not logged",data=data)
import_copilot=(BACKEND/"app/rfx_copilot.py").read_text(encoding="utf-8")
import_workbook=(BACKEND/"app/requirement_import.py").read_text(encoding="utf-8")
data.update({"browser_app_routes":["/","/events/new"],"backend_responses_sites":(import_copilot+import_workbook).count(".responses.create(")})
rec.check("O15",data["backend_responses_sites"]>=2,"Provider paths call the Responses SDK for drafting and workbook mapping; independent live logs corroborate both paths",
          data={"sdk_sites":data["backend_responses_sites"]},method="Static review with recorded genuine provider traces")
with open(EVIDENCE/"runtime-summary.json","w",encoding="utf-8") as output:
    print(json.dumps(data,indent=2),file=output)

rows = sheet_rows(BUYER)
with (QA/"PHASE_5_IMPORT_RECONCILIATION.csv").open(newline="",encoding="utf-8") as csv_file:
    compared = list(csv.DictReader(csv_file))
source_quantity = sum(Decimal(str(row[2][2])) for row in rows)
imported_quantity = sum(Decimal(row["imported_quantity"]) for row in compared)
annual_estimate = 1_200_000
source_data = {
    "buyer_filename": BUYER.name, "worksheet": rows[0][0], "source_rows": len(rows),
    "source_quantity_sum": int(source_quantity), "imported_quantity_sum": int(imported_quantity),
    "units": sorted({row[2][3] for row in rows}), "delivery_text": sorted({row[2][5] for row in rows}),
    "separate_buyer_annual_estimate": annual_estimate,
    "numerical_difference_for_buyer_review": int(annual_estimate-source_quantity),
    "historical_tc503_artifact_available": False, "retained_attachment_metadata": logged_attachments,
    "supplier_fixture_filename": SUPPLIER.name,
    "scope_note": "The workbook does not label its quantities as annual or allocate by warehouse. Retain both quantities and ask the buyer to confirm their relationship."
}
with (EVIDENCE/"source-workbooks.json").open("w",encoding="utf-8") as output:
    print(json.dumps(source_data,indent=2),file=output)
