"""Export the seeded buyer requirements as a synthetic UAT workbook."""

from pathlib import Path

from openpyxl import Workbook

from scripts.generate_demo_data import build_line_items, normalize_zip_timestamps


OUTPUT = Path(__file__).resolve().parents[1] / "fixtures" / "buyer_requirements" / "SYN-BUYER-30_requirements.xlsx"


def write_buyer_workbook(path: Path = OUTPUT) -> Path:
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Buyer Requirements"
    worksheet.append(["Item code", "Description", "Quantity", "UOM", "Technical specifications", "Delivery requirement"])
    for item in build_line_items():
        specifications = "\n".join(
            f"{key.replace('_', ' ')}: {value}" for key, value in item["specifications"].items()
        )
        worksheet.append([
            item["line_code"], item["description"], item["requested_quantity"], item["uom"],
            specifications, item["delivery_requirement"],
        ])
    worksheet.freeze_panes = "A2"
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(path)
    workbook.close()
    normalize_zip_timestamps(path)
    return path


if __name__ == "__main__":
    print(write_buyer_workbook())
