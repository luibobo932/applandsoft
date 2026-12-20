"""Send a full workbook to the existing Landsoft chat. Never log property data."""

import json
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from io import BytesIO
from urllib.parse import urlencode

import telegram_call_ranking_report as report
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter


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
            r = rows.setdefault(key, dict(log, staff=set(), calls=set(), last=when))
            r["staff"].add(log["employee_id"])
            r["calls"].add(log["log_id"])
            r["last"] = max(r["last"], when)
    for r in rows.values():
        r["call_count"] = len(r.pop("calls"))
        r["staff_count"] = len(r.pop("staff"))
    return sorted(
        rows.values(),
        key=lambda r: (r["call_count"], r["staff_count"], r["last"]),
        reverse=True,
    )


def build(sessions, get):
    ids = sorted({r["landsoft_id"] for _, rows in sessions for r in rows})

    def lookup(key):
        try:
            d = get(f"/properties/{key}")
            if d.get("landsoft_id") == key:
                return {
                    k: d.get(k)
                    for k in ("owner_name", "contact_phone", "price", "area")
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
        ws.merge_cells("A1:K1")
        ws["A1"] = "LANDSOFT   |   " + caption + "   ·   Giờ Việt Nam"
        ws.append(
            [
                "STT",
                "Mã căn",
                "Địa chỉ",
                "Quận",
                "Diện tích (m²)",
                "Giá (tỷ đồng)",
                "Tên chủ",
                "Số điện thoại",
                "Lượt mở",
                "Số NV",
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
                    r.get("area") or d.get("area"),
                    r.get("price") or (d.get("price") or 0) / 1e9 or None,
                    d.get("owner_name") or "Chưa có",
                    d.get("contact_phone") or r.get("owner_phone") or "Chưa có",
                    r["call_count"],
                    r["staff_count"],
                    r["last"],
                ]
            )
            for col in "CDGH":
                ws[f"{col}{i + 2}"].data_type = "s"
            ws[f"H{i + 2}"].number_format = "@"
            ws[f"K{i + 2}"].number_format = "dd/mm/yyyy hh:mm:ss"
        for j, w in enumerate([9, 14, 44, 21, 21, 19, 32, 24, 14, 12, 26], 1):
            ws.column_dimensions[get_column_letter(j)].width = w
        for n in (1, 2):
            ws.row_dimensions[n].height = 25
            for c in ws[n]:
                c.font = Font(bold=True, color="FFFFFF", size=12 if n == 1 else 11)
                c.fill = PatternFill("solid", fgColor="15344B" if n == 1 else "007568")
        ws.freeze_panes = "C3"
        ws.auto_filter.ref = f"A2:K{ws.max_row}"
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
