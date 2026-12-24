"""Send a full workbook to the existing Landsoft chat. Never log property data."""

import json
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from io import BytesIO
from textwrap import wrap
from urllib.parse import urlencode

import telegram_call_ranking_report as report
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


COLUMN_WIDTHS = (6.5, 10, 28, 11, 16, 13.5, 14, 18, 10, 8.5, 43, 19)
WRAPPED_COLUMNS = (3, 4, 7, 8, 11)
CENTERED_COLUMNS = (1, 2, 4, 5, 9, 10, 12)
REPORT_ZOOM = 95
STAFF_SEPARATOR = " · "
LAST_OPEN_FORMAT = "dd/mm/yyyy hh:mm"


def retry_read(fn):
    for attempt in range(3):
        try:
            return fn()
        except (OSError, ValueError):
            if attempt == 2:
                raise
            time.sleep(2**attempt)


def collect(end, get):
    start = end - timedelta(days=1)
    rows = {}
    for day in (start.date(), end.date()):
        page = get(
            "/call-logs?" + urlencode({"from_date": day, "to_date": day, "limit": 500})
        )
        if page["total"] > 500:
            raise RuntimeError("Daily log limit exceeded")
        for log in page["items"]:
            when = datetime.fromisoformat(log["called_at"])
            if not start <= when < end:
                continue
            key = log["landsoft_id"]
            r = rows.setdefault(key, dict(log, staff={}, calls=set(), last=when))
            employee_id = log["employee_id"]
            employee_name = (log.get("employee_name") or "").strip()
            # Gộp theo mã nhân viên để một người mở nhiều lần chỉ hiện một tên.
            if employee_name or employee_id not in r["staff"]:
                r["staff"][employee_id] = (
                    employee_name or (log.get("employee_code") or "").strip() or f"NV {employee_id}"
                )
            r["calls"].add(log["log_id"])
            r["last"] = max(r["last"], when)
    for r in rows.values():
        r["call_count"] = len(r.pop("calls"))
        r["employee_names"] = sorted(r.pop("staff").values(), key=str.casefold)
        r["staff_count"] = len(r["employee_names"])
    return sorted(
        rows.values(),
        key=lambda r: (r["call_count"], r["staff_count"], r["last"]),
        reverse=True,
    )


def property_size(row, detail):
    width = row.get("width") or detail.get("width")
    length = row.get("length") or detail.get("length")
    if not width and not length:
        return None
    return f"{report.fmt_num(width) or '–'} × {report.fmt_num(length) or '–'}"


def format_sheet(ws):
    for j, width in enumerate(COLUMN_WIDTHS, 1):
        ws.column_dimensions[get_column_letter(j)].width = width
    ws.sheet_view.zoomScale = REPORT_ZOOM

    for number, height in ((1, 23), (2, 21)):
        ws.row_dimensions[number].height = height
        for cell in ws[number]:
            cell.font = Font(name="Calibri", bold=True, color="FFFFFF", size=12 if number == 1 else 10)
            cell.fill = PatternFill("solid", fgColor="15344B" if number == 1 else "007568")
            cell.alignment = Alignment(vertical="center")

    body_font = Font(name="Calibri", size=10)
    for row in ws.iter_rows(min_row=3):
        max_lines = 1
        for cell in row:
            col = cell.column
            wrapped = col in WRAPPED_COLUMNS
            cell.font = body_font
            cell.alignment = Alignment(
                horizontal="center" if col in CENTERED_COLUMNS else None,
                vertical="center",
                wrap_text=wrapped,
            )
            if wrapped and cell.value:
                # Dự trù chỗ xuống dòng cho tên dài trong Excel.
                usable_width = int(COLUMN_WIDTHS[col - 1] * 0.84)
                lines = sum(
                    len(wrap(line, width=usable_width, break_on_hyphens=False)) or 1
                    for line in str(cell.value).splitlines()
                )
                max_lines = max(max_lines, lines)
        ws.row_dimensions[row[0].row].height = min(409, max(16, 4 + 13 * max_lines))


def build(sessions, get):
    ids = sorted({r["landsoft_id"] for _, rows in sessions for r in rows})

    def lookup(key):
        try:
            d = get(f"/properties/{key}")
            if d.get("landsoft_id") == key:
                return {
                    k: d.get(k)
                    for k in ("owner_name", "contact_phone", "price", "width", "length")
                }
        except (ValueError, OSError):
            pass
        return {}

    with ThreadPoolExecutor(4) as pool:
        details = dict(zip(ids, pool.map(lookup, ids)))
    wb = Workbook()
    wb.remove(wb.active)
    summaries = []
    for end, rows in sessions:
        start = end - timedelta(days=1)
        total = sum(r["call_count"] for r in rows)
        caption = f"{start:%d/%m %H:%M} – {end:%d/%m %H:%M} · {len(rows)} căn · {total} lượt mở"
        summaries.append(caption)
        ws = wb.create_sheet(end.strftime("%d-%m-%Y %Hh%M"))
        ws.merge_cells("A1:L1")
        ws["A1"] = "LANDSOFT   |   " + caption + "   ·   Giờ Việt Nam"
        ws.append(
            [
                "STT",
                "Mã căn",
                "Địa chỉ",
                "Quận",
                "Ngang × Dài (m)",
                "Giá (tỷ đồng)",
                "Tên chủ",
                "Số điện thoại",
                "Lượt mở",
                "Số NV",
                "Nhân viên mở số",
                "Mở gần nhất",
            ]
        )
        for i, r in enumerate(rows, 1):
            d = details[r["landsoft_id"]]
            ws.append(
                [
                    i,
                    r["landsoft_id"],
                    r.get("address"),
                    r.get("district_name"),
                    property_size(r, d),
                    r.get("price") or (d.get("price") or 0) / 1e9 or None,
                    d.get("owner_name") or "Chưa có",
                    d.get("contact_phone") or r.get("owner_phone") or "Chưa có",
                    r["call_count"],
                    r["staff_count"],
                    STAFF_SEPARATOR.join(r["employee_names"]),
                    r["last"],
                ]
            )
            for col in "CDEGHK":
                ws[f"{col}{i + 2}"].data_type = "s"
            ws[f"H{i + 2}"].number_format = "@"
            ws[f"L{i + 2}"].number_format = LAST_OPEN_FORMAT
        format_sheet(ws)
        ws.freeze_panes = "C3"
        ws.auto_filter.ref = f"A2:L{ws.max_row}"
    buf = BytesIO()
    wb.save(buf)
    check = load_workbook(BytesIO(buf.getvalue()))
    for sheet, (_, rows) in zip(check, sessions):
        if sheet.max_row != 2 + len(rows) or any(
            c.data_type == "f" for row in sheet for c in row
        ):
            raise RuntimeError("Workbook validation failed")
    return (
        buf.getvalue(),
        "📊 Landsoft · Toàn bộ căn đã mở số điện thoại\n"
        + "\n".join(summaries)
        + "\nGiờ Việt Nam · Mỗi trang tính là một kỳ 24 giờ.",
    )


def send_file(content, caption, name):
    token = os.environ["TELEGRAM_BOT_TOKEN"].strip()
    chat = os.environ["TELEGRAM_CHAT_ID"].strip()
    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    proc = subprocess.run(
        [
            "curl",
            "-s",
            "--max-time",
            "90",
            "--form-string",
            "chat_id=" + chat,
            "--form-string",
            "caption=" + caption,
            "-F",
            f"document=@-;filename={name};type={mime}",
            f"https://api.telegram.org/bot{token}/sendDocument",
        ],
        check=True,
        input=content,
        capture_output=True,
    )
    payload = json.loads(proc.stdout)
    msg = payload.get("result", {})
    doc = msg.get("document", {})
    if (
        not payload.get("ok")
        or doc.get("file_name") != name
        or doc.get("file_size") != len(content)
    ):
        raise RuntimeError("Excel delivery not confirmed")
    print("Telegram confirmed Excel", msg["message_id"], len(content), "bytes")


def main():
    for key in (
        "REPORT_LOGIN_USER",
        "REPORT_LOGIN_PASSWORD",
        "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_CHAT_ID",
    ):
        if not os.environ.get(key, "").strip():
            raise RuntimeError("Missing report configuration")
    now = report.now_vn()
    cutoff = os.getenv("EXCEL_ONLY_ENDS", "")
    ends = [datetime.fromisoformat(x) for x in cutoff.split(",")] if cutoff else [now]
    token = retry_read(report.login)

    def get(path):
        return retry_read(
            lambda: report._request_json(
                report.api_base() + path, {"Authorization": "Bearer " + token}
            )
        )

    sessions = [(end, collect(end, get)) for end in ends]
    if not cutoff:
        rows = sessions[0][1]
        data = {
            "items": rows[: int(os.getenv("REPORT_TOP") or 15)],
            "total_calls": sum(r["call_count"] for r in rows),
            "total_houses": len(rows),
        }
        report.send_telegram(report.build_message(data, 24))
    content, caption = build(sessions, get)
    send_file(content, caption, f"Landsoft-24h-{ends[0]:%Y-%m-%d-%H%M}.xlsx")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - keep credentials and customer data out of CI logs
        print("Report failed:", type(exc).__name__, getattr(exc, "code", ""))
        raise SystemExit(1)
