from __future__ import annotations

import re
from typing import Any

from app.core.landsoft_crypto import decrypt_landsoft_password
from app.db.sqlserver import open_sql_connection
from app.repositories.gateway import AuthenticatedUser
from app.repositories.property_address import (
    match_property_address,
    match_property_source_link,
    source_listing_id_from_url,
)
from app.schemas.properties import ListingAddressLookup, ListingAddressMatch


class SqlLandsoftGateway:
    _ADDRESS_KEYWORD_PATTERN = re.compile(
        r"^\s*(?P<house>\d[\w./-]*)[\s,]+(?P<street>.+?)\s*$",
        re.UNICODE,
    )

    LIST_BASE_SQL = """
        FROM dbo.mglbcBanChoThue bc
        LEFT JOIN dbo.Huyen h ON h.MaHuyen = bc.MaHuyen
        LEFT JOIN dbo.Xa x ON x.MaXa = bc.MaXa
        LEFT JOIN dbo.Street s ON s.ID = bc.StreetID
        LEFT JOIN dbo.LoaiBDS lbds ON lbds.MaLBDS = bc.MaLBDS
        LEFT JOIN dbo.mglbcTrangThai tt ON tt.MaTT = bc.MaTT
        LEFT JOIN dbo.KhachHang kh ON kh.MaKH = bc.MaKH
        LEFT JOIN dbo.mglCapDo cd ON cd.MaCD = bc.MaCD
        LEFT JOIN dbo.mglNguon nguon ON nguon.MaNguon = bc.MaNguon
        LEFT JOIN dbo.PhuongHuong ph ON ph.MaPhuongHuong = bc.MaHuong
        LEFT JOIN dbo.NhanVien nvkd ON nvkd.MaNV = bc.MaNVKD
        WHERE bc.KichHoat = 1
    """

    LIST_SELECT_SQL = """
        SELECT
            bc.MaBC AS landsoft_id,
            COALESCE(NULLIF(bc.SoDK, N''), NULLIF(bc.KyHieu, N''), CAST(bc.MaBC AS nvarchar(20))) AS code,
            COALESCE(
                NULLIF(bc.TieuDe, N''),
                NULLIF(LTRIM(RTRIM(COALESCE(lbds.TenLBDS, N'') + N' ' + COALESCE(s.Names, N''))), N''),
                N'Căn ' + CAST(bc.MaBC AS nvarchar(20))
            ) AS title,
            CAST(bc.MaHuyen AS nvarchar(20)) AS district_code,
            h.TenHuyen AS district_name,
            CAST(bc.MaXa AS nvarchar(20)) AS ward_code,
            x.TenXa AS ward_name,
            LTRIM(RTRIM(
                COALESCE(bc.SoNha, N'')
                + CASE WHEN ISNULL(bc.SoNha, N'') <> N'' AND ISNULL(s.Names, N'') <> N'' THEN N' ' ELSE N'' END
                + COALESCE(s.Names, N'')
            )) AS address,
            CAST(bc.ThanhTien AS float) AS price,
            CAST(COALESCE(NULLIF(bc.DienTich, 0), NULLIF(bc.DienTichKV, 0), NULLIF(bc.DienTichXD, 0)) AS float) AS area,
            CAST(bc.MaTT AS nvarchar(20)) AS status_code,
            tt.TenTT AS status_name,
            COALESCE(NULLIF(CAST(bc.NoiDung AS nvarchar(max)), N''), NULLIF(bc.DienGiai, N''), NULLIF(bc.TieuDe, N''), N'') AS description,
            LTRIM(RTRIM(COALESCE(kh.HoKH, N'') + CASE WHEN ISNULL(kh.HoKH, N'') <> N'' AND ISNULL(kh.TenKH, N'') <> N'' THEN N' ' ELSE N'' END + COALESCE(kh.TenKH, N''))) AS owner_name,
            COALESCE(NULLIF(kh.DiDong, N''), NULLIF(bc.DienThoaiNDD, N''), N'') AS contact_phone,
            CAST(COALESCE(NULLIF(bc.NgangKV, 0), 0) AS float) AS width,
            CAST(COALESCE(NULLIF(bc.DaiKV, 0), 0) AS float) AS length,
            bc.NgayDK AS created_at,
            COALESCE(bc.SoNha, N'') AS house_number,
            COALESCE(s.Names, N'') AS street_name,
            COALESCE(lbds.TenLBDS, N'') AS property_type_name,
            COALESCE(cd.TenCD, N'') AS grade_name,
            COALESCE(nguon.TenNguon, N'') AS source_name,
            COALESCE(ph.TenPhuongHuong, N'') AS direction_name,
            COALESCE(NULLIF(nvkd.HoTen, N''), NULLIF(nvkd.MaSo, N''), N'') AS agent_name,
            CAST(COALESCE(bc.PhiMG, 0) AS float) AS phi_mg,
            COALESCE(bc.NoteDoiGia, N'') AS note_doi_gia,
            COALESCE(bc.NoteDaBan, N'') AS note_da_ban
    """

    DETAIL_SQL = """
        SELECT
            bc.MaBC AS landsoft_id,
            COALESCE(NULLIF(bc.SoDK, N''), NULLIF(bc.KyHieu, N''), CAST(bc.MaBC AS nvarchar(20))) AS code,
            COALESCE(
                NULLIF(bc.TieuDe, N''),
                NULLIF(LTRIM(RTRIM(COALESCE(lbds.TenLBDS, N'') + N' ' + COALESCE(s.Names, N''))), N''),
                N'Căn ' + CAST(bc.MaBC AS nvarchar(20))
            ) AS title,
            CAST(bc.MaHuyen AS nvarchar(20)) AS district_code,
            h.TenHuyen AS district_name,
            CAST(bc.MaXa AS nvarchar(20)) AS ward_code,
            x.TenXa AS ward_name,
            LTRIM(RTRIM(
                COALESCE(bc.SoNha, N'')
                + CASE WHEN ISNULL(bc.SoNha, N'') <> N'' AND ISNULL(s.Names, N'') <> N'' THEN N' ' ELSE N'' END
                + COALESCE(s.Names, N'')
            )) AS address,
            CAST(bc.ThanhTien AS float) AS price,
            CAST(COALESCE(NULLIF(bc.DienTich, 0), NULLIF(bc.DienTichKV, 0), NULLIF(bc.DienTichXD, 0)) AS float) AS area,
            CAST(bc.MaTT AS nvarchar(20)) AS status_code,
            tt.TenTT AS status_name,
            COALESCE(NULLIF(CAST(bc.NoiDung AS nvarchar(max)), N''), NULLIF(bc.DienGiai, N''), NULLIF(bc.TieuDe, N''), N'') AS description,
            LTRIM(RTRIM(COALESCE(kh.HoKH, N'') + CASE WHEN ISNULL(kh.HoKH, N'') <> N'' AND ISNULL(kh.TenKH, N'') <> N'' THEN N' ' ELSE N'' END + COALESCE(kh.TenKH, N''))) AS owner_name,
            COALESCE(NULLIF(kh.DiDong, N''), NULLIF(bc.DienThoaiNDD, N''), N'') AS contact_phone,
            CAST(bc.MaPL AS nvarchar(20)) AS legal_status_code,
            pl.TenPL AS legal_status_name,
            CAST(COALESCE(NULLIF(bc.MaHuong, 0), 0) AS nvarchar(20)) AS direction_code,
            ph.TenPhuongHuong AS direction_name,
            CAST(bc.MaLBDS AS nvarchar(20)) AS property_type_code,
            lbds.TenLBDS AS property_type_name,
            CAST(bc.MaNguon AS nvarchar(20)) AS source_code,
            nguon.TenNguon AS source_name,
            bc.NgayDK AS created_at,
            COALESCE(NULLIF(nvkd.HoTen, N''), NULLIF(nvkd.MaSo, N''), N'') AS created_by
        FROM dbo.mglbcBanChoThue bc
        LEFT JOIN dbo.Huyen h ON h.MaHuyen = bc.MaHuyen
        LEFT JOIN dbo.Xa x ON x.MaXa = bc.MaXa
        LEFT JOIN dbo.Street s ON s.ID = bc.StreetID
        LEFT JOIN dbo.LoaiBDS lbds ON lbds.MaLBDS = bc.MaLBDS
        LEFT JOIN dbo.mglbcTrangThai tt ON tt.MaTT = bc.MaTT
        LEFT JOIN dbo.KhachHang kh ON kh.MaKH = bc.MaKH
        LEFT JOIN dbo.PhapLy pl ON pl.MaPL = bc.MaPL
        LEFT JOIN dbo.PhuongHuong ph ON ph.MaPhuongHuong = bc.MaHuong
        LEFT JOIN dbo.mglNguon nguon ON nguon.MaNguon = bc.MaNguon
        LEFT JOIN dbo.NhanVien nvkd ON nvkd.MaNV = bc.MaNVKD
        WHERE bc.MaBC = ?
    """

    NOTES_SQL = """
        SELECT
            nx.ID AS note_id,
            nx.NgayXL AS created_at,
            COALESCE(NULLIF(nv.MaSo, N''), NULLIF(nv.HoTen, N''), N'Landsoft') AS created_by,
            LTRIM(RTRIM(
                COALESCE(NULLIF(nx.TieuDe, N''), N'')
                + CASE WHEN ISNULL(nx.TieuDe, N'') <> N'' AND ISNULL(nx.NoiDung, N'') <> N'' THEN N': ' ELSE N'' END
                + COALESCE(NULLIF(nx.NoiDung, N''), NULLIF(nx.KetQua, N''), N'')
            )) AS content
        FROM dbo.mglbcNhatKyXuLy nx
        LEFT JOIN dbo.NhanVien nv ON nv.MaNV = COALESCE(nx.MaNVG, nx.MaNVN)
        WHERE nx.MaBC = ?
        ORDER BY nx.ID DESC
    """

    def _row_to_dict(self, cursor, row) -> dict[str, Any]:
        columns = [col[0] for col in cursor.description]
        return {columns[index]: row[index] for index in range(len(columns))}

    def _fetch_all_dicts(self, cursor) -> list[dict[str, Any]]:
        if not cursor.description:
            return []
        columns = [col[0] for col in cursor.description]
        return [{columns[index]: row[index] for index in range(len(columns))} for row in cursor.fetchall()]

    def _build_where_clause(self, filters: dict) -> tuple[str, list[Any]]:
        clauses: list[str] = []
        params: list[Any] = []

        keyword = (filters.get("keyword") or "").strip()
        if keyword:
            exact_address = self._parse_exact_address_keyword(keyword)
            if exact_address:
                house_number, street_name = exact_address
                clauses.append(
                    """
                    AND LTRIM(RTRIM(COALESCE(bc.SoNha, N''))) = ?
                    AND LTRIM(RTRIM(COALESCE(s.Names, N''))) LIKE ?
                    """
                )
                params.extend([house_number, f"%{street_name}%"])
            else:
                like = f"%{keyword}%"
                clauses.append(
                    """
                    AND (
                        bc.SoDK LIKE ? OR bc.KyHieu LIKE ? OR bc.TieuDe LIKE ? OR
                        CAST(bc.NoiDung AS nvarchar(max)) LIKE ? OR bc.DienGiai LIKE ? OR
                        bc.SoNha LIKE ? OR s.Names LIKE ? OR
                        (COALESCE(kh.HoKH, N'') + N' ' + COALESCE(kh.TenKH, N'')) LIKE ? OR
                        kh.DiDong LIKE ?
                    )
                    """
                )
                params.extend([like] * 9)

        # Quan: ho tro chon nhieu (uu tien nhieu khu vuc) qua 'districts' (CSV), van giu 'district' don le
        districts_raw = (filters.get("districts") or "").strip()
        district_codes: list[int] = []
        if districts_raw:
            district_codes = [int(code) for code in districts_raw.split(",") if code.strip().isdigit()]
        single_district = (filters.get("district") or "").strip()
        if not district_codes and single_district.isdigit():
            district_codes = [int(single_district)]
        if district_codes:
            placeholders = ",".join("?" for _ in district_codes)
            clauses.append(f"AND bc.MaHuyen IN ({placeholders})")
            params.extend(district_codes)

        street = (filters.get("street") or "").strip()
        if street:
            clauses.append("AND s.Names LIKE ?")
            params.append(f"%{street}%")

        # Tim theo SDT chu nha (khop cot KhachHang.DiDong, bo separator de khop ca so luu dang "0932..")
        phone_digits = "".join(ch for ch in (filters.get("phone") or "") if ch.isdigit())
        if len(phone_digits) >= 4:
            clauses.append(
                """
                AND REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(
                    LTRIM(RTRIM(COALESCE(kh.DiDong, N''))),
                    N' ', N''), N'.', N''), N'-', N''), N'(', N''), N')', N'') LIKE ?
                """
            )
            params.append(f"%{phone_digits}%")

        if filters.get("width_min") is not None:
            clauses.append("AND bc.NgangKV >= ?")
            params.append(float(filters["width_min"]))

        ward = (filters.get("ward") or "").strip()
        if ward:
            clauses.append("AND bc.MaXa = ?")
            params.append(int(ward))

        status = (filters.get("status") or "").strip()
        if status:
            clauses.append("AND bc.MaTT = ?")
            params.append(int(status))

        # Loai nha: ho tro nhieu ma (vd nhom Nha hem = 2,12,13,14) qua 'property_types' CSV
        property_types_raw = (filters.get("property_types") or "").strip()
        type_codes: list[int] = []
        if property_types_raw:
            type_codes = [int(code) for code in property_types_raw.split(",") if code.strip().isdigit()]
        single_type = (filters.get("property_type") or "").strip()
        if not type_codes and single_type.isdigit():
            type_codes = [int(single_type)]
        if type_codes:
            placeholders = ",".join("?" for _ in type_codes)
            clauses.append(f"AND bc.MaLBDS IN ({placeholders})")
            params.extend(type_codes)

        if filters.get("price_min") is not None:
            clauses.append("AND bc.ThanhTien >= ?")
            params.append(float(filters["price_min"]) * 1_000_000_000)

        if filters.get("price_max") is not None:
            clauses.append("AND bc.ThanhTien <= ?")
            params.append(float(filters["price_max"]) * 1_000_000_000)

        if filters.get("area_min") is not None:
            clauses.append("AND COALESCE(NULLIF(bc.DienTich, 0), NULLIF(bc.DienTichKV, 0), NULLIF(bc.DienTichXD, 0)) >= ?")
            params.append(float(filters["area_min"]))

        if filters.get("area_max") is not None:
            clauses.append("AND COALESCE(NULLIF(bc.DienTich, 0), NULLIF(bc.DienTichKV, 0), NULLIF(bc.DienTichXD, 0)) <= ?")
            params.append(float(filters["area_max"]))

        return "\n".join(clauses), params

    @classmethod
    def _parse_exact_address_keyword(cls, keyword: str) -> tuple[str, str] | None:
        """Nhận diện từ khóa dạng 'số nhà + tên đường' để tìm đồng thời hai trường."""
        match = cls._ADDRESS_KEYWORD_PATTERN.match(keyword)
        if not match:
            return None

        house_number = match.group("house").strip()
        street_name = match.group("street").strip(" ,")
        street_name = re.sub(r"^(?:đường|duong)\s+", "", street_name, flags=re.IGNORECASE)
        if not street_name or not any(character.isalpha() for character in street_name):
            return None
        return house_number, street_name

    def _fetch_first_result(self, cursor):
        while True:
            if cursor.description is not None:
                return cursor.fetchone()
            if not cursor.nextset():
                return None

    @staticmethod
    def _split_owner_name(full_name: str | None) -> tuple[str, str]:
        cleaned = (full_name or "").strip()
        if not cleaned:
            return "", ""
        parts = [part for part in cleaned.split() if part]
        if len(parts) == 1:
            return "", parts[0]
        return " ".join(parts[:-1]), parts[-1]

    @staticmethod
    def _extract_house_number(address: str, street_name: str | None) -> str:
        cleaned_address = address.strip()
        cleaned_street = (street_name or "").strip()
        if not cleaned_address or not cleaned_street:
            return cleaned_address

        if cleaned_address.casefold().endswith(cleaned_street.casefold()):
            house_number = cleaned_address[: len(cleaned_address) - len(cleaned_street)].rstrip(" ,-/")
            if house_number:
                return house_number
        return cleaned_address

    @staticmethod
    def _price_to_vnd(price_in_billion: float) -> float:
        return round(price_in_billion * 1_000_000_000, 4)

    @staticmethod
    def _format_price_text(price_in_billion: float) -> str:
        total_million = int(round(price_in_billion * 1000))
        billions = total_million // 1000
        millions = total_million % 1000
        if billions > 0 and millions > 0:
            # Landsoft desktop luu 2 dau cach: "17 tỷ  500 triệu"
            return f"{billions} tỷ  {millions} triệu"
        if billions > 0:
            return f"{billions} tỷ"
        return f"{millions} triệu"

    def find_owner_by_phone(self, phone: str) -> dict:
        """Tim khach hang (chu nha) co SDT trung KHOP CHINH XAC (sau khi bo separator).
        Tra ve {count, owner_name} — giong check 'Số di động đã có trong hệ thống' cua Landsoft."""
        digits = "".join(ch for ch in (phone or "") if ch.isdigit())
        if len(digits) < 9:
            return {"count": 0, "owner_name": None}
        normalized = (
            "REPLACE(REPLACE(REPLACE(REPLACE(REPLACE("
            "LTRIM(RTRIM(COALESCE(DiDong, N''))),"
            "N' ', N''), N'.', N''), N'-', N''), N'(', N''), N')', N'')"
        )
        with open_sql_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                f"""
                SELECT COUNT(*) AS cnt,
                       MAX(LTRIM(RTRIM(COALESCE(HoKH, N'') + N' ' + COALESCE(TenKH, N'')))) AS owner_name
                FROM dbo.KhachHang
                WHERE {normalized} = ?
                """,
                digits,
            )
            row = cursor.fetchone()
            if not row or not row[0]:
                return {"count": 0, "owner_name": None}
            name = (row[1] or "").strip() or None
            return {"count": int(row[0]), "owner_name": name}

    @staticmethod
    def _norm_phone_sql(column: str) -> str:
        return (
            "REPLACE(REPLACE(REPLACE(REPLACE(REPLACE("
            f"LTRIM(RTRIM(COALESCE({column}, N''))),"
            "N' ', N''), N'.', N''), N'-', N''), N'(', N''), N')', N'')"
        )

    def get_next_property_code(self) -> int:
        """So DK du kien cho can moi — giong o 'So DK' tu hien khi mo form Landsoft."""
        with open_sql_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT ISNULL(MAX(MaBC), 0) + 1 FROM dbo.mglbcBanChoThue")
            return int(cursor.fetchone()[0])

    def check_house_number(
        self, house_number: str, district_code: str | None = None, street_name: str | None = None
    ) -> dict:
        """So nha da co trong kho chua — de form to do nhu logic SDT trung."""
        house = (house_number or "").strip()
        if not house:
            return {"count": 0, "sample": None}
        where = "WHERE bc.KichHoat = 1 AND LTRIM(RTRIM(COALESCE(bc.SoNha, N''))) = ?"
        params: list = [house]
        if district_code and str(district_code).isdigit():
            where += " AND bc.MaHuyen = ?"
            params.append(int(district_code))
        street = (street_name or "").strip()
        if street:
            where += " AND LTRIM(RTRIM(COALESCE(s.Names, N''))) = ?"
            params.append(street)
        with open_sql_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                f"""
                SELECT COUNT(*),
                       MAX(LTRIM(RTRIM(COALESCE(bc.SoNha, N'') + N' ' + COALESCE(s.Names, N''))))
                FROM dbo.mglbcBanChoThue bc
                LEFT JOIN dbo.Street s ON s.ID = bc.StreetID
                {where}
                """,
                params,
            )
            row = cursor.fetchone()
            return {"count": int(row[0] or 0), "sample": row[1]}

    def lookup_listing_address(self, address: ListingAddressLookup) -> ListingAddressMatch:
        base_query = """
            SELECT bc.LinkSource AS source_url, bc.DienGiai AS description, bc.SoNha AS house_number, s.Names AS street,
                   h.TenHuyen AS district, x.TenXa AS ward,
                   kh.DiDong AS owner_phone, kh.DiDong2 AS owner_phone2,
                   bc.NgayDK AS registered_at, bc.NgayCN AS updated_at,
                   DATEPART(TZOFFSET, SYSDATETIMEOFFSET()) AS database_utc_offset_minutes
            FROM dbo.mglbcBanChoThue bc
            LEFT JOIN dbo.Street s ON s.ID = bc.StreetID
            LEFT JOIN dbo.Huyen h ON h.MaHuyen = bc.MaHuyen
            LEFT JOIN dbo.Xa x ON x.MaXa = bc.MaXa
            LEFT JOIN dbo.KhachHang kh ON kh.MaKH = bc.MaKH
        """
        with open_sql_connection() as conn:
            cursor = conn.cursor()
            if address.source_listing_id:
                cursor.execute(
                    f"""
                    {base_query}
                    WHERE CAST(bc.LinkSource AS nvarchar(max)) LIKE ?
                       OR bc.DienGiai LIKE ?
                    ORDER BY bc.MaBC DESC
                    """,
                    f"%/{address.source_listing_id}.htm%",
                    f"%Nguồn Chợ Tốt:%/{address.source_listing_id}.htm%",
                )
                match = match_property_source_link(address, self._fetch_all_dicts(cursor))
                if match.match_count or match.ambiguous:
                    return match
            if not address.house_number:
                return ListingAddressMatch()
            house_number = "".join(address.house_number.replace("\u200b", "").split()).upper()
            cursor.execute(
                f"""
                {base_query}
                WHERE UPPER(REPLACE(REPLACE(REPLACE(REPLACE(bc.SoNha, N' ', N''), NCHAR(160), N''),
                           NCHAR(9), N''), NCHAR(8203), N'')) = ?
                ORDER BY bc.MaBC DESC
                """,
                house_number,
            )
            return match_property_address(address, self._fetch_all_dicts(cursor))

    def list_customers(self, keyword: str | None, page: int, page_size: int) -> tuple[list[dict], int]:
        """Danh ba khach hang Landsoft: tim theo ten hoac SDT, phan trang."""
        page = max(int(page or 1), 1)
        page_size = max(min(int(page_size or 30), 200), 1)
        offset = (page - 1) * page_size
        kw = (keyword or "").strip()
        digits = "".join(ch for ch in kw if ch.isdigit())

        where = "WHERE 1=1"
        params: list = []
        if kw:
            if len(digits) >= 4 and len(digits) >= len(kw) - 3:
                # Keyword chu yeu la so -> tim theo SDT (ca DiDong va DiDong2)
                where += (
                    f" AND ({self._norm_phone_sql('kh.DiDong')} LIKE ?"
                    f" OR {self._norm_phone_sql('kh.DiDong2')} LIKE ?)"
                )
                params += [f"%{digits}%", f"%{digits}%"]
            else:
                where += (
                    " AND LTRIM(RTRIM(COALESCE(kh.HoKH, N'') + N' ' + COALESCE(kh.TenKH, N''))) LIKE ?"
                )
                params.append(f"%{kw}%")

        base = "FROM dbo.KhachHang kh LEFT JOIN dbo.NhanVien nv ON nv.MaNV = kh.MaNV"
        select = """
            SELECT
                kh.MaKH,
                LTRIM(RTRIM(COALESCE(kh.HoKH, N'') + CASE WHEN ISNULL(kh.HoKH, N'') <> N'' AND ISNULL(kh.TenKH, N'') <> N'' THEN N' ' ELSE N'' END + COALESCE(kh.TenKH, N''))) AS full_name,
                NULLIF(LTRIM(RTRIM(COALESCE(kh.DiDong, N''))), N'') AS phone,
                NULLIF(LTRIM(RTRIM(COALESCE(kh.DiDong2, N''))), N'') AS phone2,
                NULLIF(LTRIM(RTRIM(COALESCE(kh.DiaChi, N''))), N'') AS address,
                CONVERT(nvarchar(19), kh.NgayDangKy, 120) AS registered_at,
                nv.HoTen AS staff_name,
                (SELECT COUNT(*) FROM dbo.mglbcBanChoThue bc WHERE bc.MaKH = kh.MaKH) AS property_count
        """
        with open_sql_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(f"SELECT COUNT(*) {base} {where}", params)
            total = int(cursor.fetchone()[0])
            cursor.execute(
                f"{select} {base} {where} ORDER BY kh.MaKH DESC OFFSET ? ROWS FETCH NEXT ? ROWS ONLY",
                (*params, offset, page_size),
            )
            columns = [c[0] for c in cursor.description]
            items = [dict(zip(columns, row)) for row in cursor.fetchall()]
        for item in items:
            item["makh"] = int(item.pop("MaKH"))
            item["full_name"] = item.get("full_name") or f"KH {item['makh']}"
            item["property_count"] = int(item.get("property_count") or 0)
        return items, total

    def get_customer(self, makh: int) -> dict | None:
        """Ho so khach hang: thong tin + ghi chu + danh sach can dang dung ten."""
        with open_sql_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT
                    kh.MaKH,
                    LTRIM(RTRIM(COALESCE(kh.HoKH, N'') + CASE WHEN ISNULL(kh.HoKH, N'') <> N'' AND ISNULL(kh.TenKH, N'') <> N'' THEN N' ' ELSE N'' END + COALESCE(kh.TenKH, N''))) AS full_name,
                    NULLIF(LTRIM(RTRIM(COALESCE(kh.DiDong, N''))), N'') AS phone,
                    NULLIF(LTRIM(RTRIM(COALESCE(kh.DiDong2, N''))), N'') AS phone2,
                    NULLIF(LTRIM(RTRIM(COALESCE(kh.DiaChi, N''))), N'') AS address,
                    CONVERT(nvarchar(19), kh.NgayDangKy, 120) AS registered_at,
                    nv.HoTen AS staff_name,
                    NULLIF(LTRIM(RTRIM(COALESCE(kh.Email, N''))), N'') AS email,
                    NULLIF(LTRIM(RTRIM(CAST(COALESCE(kh.GhiChu, N'') AS nvarchar(max)))), N'') AS note_text
                FROM dbo.KhachHang kh
                LEFT JOIN dbo.NhanVien nv ON nv.MaNV = kh.MaNV
                WHERE kh.MaKH = ?
                """,
                makh,
            )
            row = cursor.fetchone()
            if not row:
                return None
            columns = [c[0] for c in cursor.description]
            detail = dict(zip(columns, row))
            detail["makh"] = int(detail.pop("MaKH"))
            detail["full_name"] = detail.get("full_name") or f"KH {detail['makh']}"

            cursor.execute(
                """
                SELECT CONVERT(nvarchar(19), NgayGhiChu, 120) AS created_at,
                       NULLIF(LTRIM(RTRIM(COALESCE(TieuDe, N''))), N'') AS title,
                       NULLIF(LTRIM(RTRIM(CAST(COALESCE(NoiDung, N'') AS nvarchar(max)))), N'') AS content
                FROM dbo.KhachHang_GhiChu WHERE MaKH = ? ORDER BY STT DESC
                """,
                makh,
            )
            note_cols = [c[0] for c in cursor.description]
            detail["notes"] = [dict(zip(note_cols, r)) for r in cursor.fetchall()]

            cursor.execute(
                """
                SELECT TOP 100
                    bc.MaBC AS landsoft_id,
                    COALESCE(
                        NULLIF(bc.TieuDe, N''),
                        NULLIF(LTRIM(RTRIM(COALESCE(bc.SoNha, N'') + N' ' + COALESCE(s.Names, N''))), N''),
                        N'Căn ' + CAST(bc.MaBC AS nvarchar(20))
                    ) AS title,
                    LTRIM(RTRIM(
                        COALESCE(bc.SoNha, N'')
                        + CASE WHEN ISNULL(bc.SoNha, N'') <> N'' AND ISNULL(s.Names, N'') <> N'' THEN N' ' ELSE N'' END
                        + COALESCE(s.Names, N'')
                    )) AS address,
                    h.TenHuyen AS district_name,
                    CAST(bc.ThanhTien AS float) AS price,
                    CAST(COALESCE(NULLIF(bc.DienTich, 0), NULLIF(bc.DienTichKV, 0), 0) AS float) AS area,
                    tt.TenTT AS status_name,
                    CONVERT(nvarchar(19), bc.NgayDK, 120) AS created_at
                FROM dbo.mglbcBanChoThue bc
                LEFT JOIN dbo.Street s ON s.ID = bc.StreetID
                LEFT JOIN dbo.Huyen h ON h.MaHuyen = bc.MaHuyen
                LEFT JOIN dbo.mglbcTrangThai tt ON tt.MaTT = bc.MaTT
                WHERE bc.MaKH = ?
                ORDER BY bc.MaBC DESC
                """,
                makh,
            )
            prop_cols = [c[0] for c in cursor.description]
            detail["properties"] = [dict(zip(prop_cols, r)) for r in cursor.fetchall()]
            return detail

    def list_employees(self, keyword: str | None, page: int, page_size: int) -> tuple[list[dict], int]:
        """Danh ba nhan vien: ten, ma so, phong ban, chuc vu, SDT."""
        page = max(int(page or 1), 1)
        page_size = max(min(int(page_size or 50), 500), 1)
        offset = (page - 1) * page_size
        kw = (keyword or "").strip()
        where = "WHERE 1=1"
        params: list = []
        if kw:
            where += " AND (nv.HoTen LIKE ? OR nv.MaSo LIKE ? OR nv.DienThoai LIKE ?)"
            params += [f"%{kw}%", f"%{kw}%", f"%{kw}%"]
        base = (
            "FROM dbo.NhanVien nv "
            "LEFT JOIN dbo.PhongBan pb ON pb.MaPB = nv.MaPB "
            "LEFT JOIN dbo.ChucVu cv ON cv.MaCV = nv.MaCV"
        )
        with open_sql_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(f"SELECT COUNT(*) {base} {where}", params)
            total = int(cursor.fetchone()[0])
            cursor.execute(
                f"""
                SELECT
                    nv.MaNV AS manv,
                    NULLIF(LTRIM(RTRIM(COALESCE(nv.MaSo, N''))), N'') AS code,
                    COALESCE(NULLIF(nv.HoTen, N''), nv.MaSo, CAST(nv.MaNV AS nvarchar(20))) AS full_name,
                    NULLIF(LTRIM(RTRIM(COALESCE(nv.DienThoai, N''))), N'') AS phone,
                    NULLIF(LTRIM(RTRIM(COALESCE(nv.Email, N''))), N'') AS email,
                    pb.TenPB AS department,
                    cv.TenCV AS role_name,
                    CAST(COALESCE(nv.Lock, 0) AS int) AS locked
                {base} {where}
                ORDER BY CAST(COALESCE(nv.Lock, 0) AS int) ASC, nv.HoTen ASC
                OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
                """,
                (*params, offset, page_size),
            )
            columns = [c[0] for c in cursor.description]
            items = [dict(zip(columns, row)) for row in cursor.fetchall()]
        for item in items:
            item["manv"] = int(item["manv"])
            item["locked"] = bool(item.get("locked"))
        return items, total

    def list_property_history(self, landsoft_id: int) -> list[dict]:
        """Lich su thay doi cua can (mglbcLichSu): ngay, dien giai, trang thai, nhan vien."""
        with open_sql_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT TOP 50
                    ls.ID AS history_id,
                    CONVERT(nvarchar(19), ls.NgayTH, 120) AS created_at,
                    NULLIF(LTRIM(RTRIM(CAST(COALESCE(ls.DienGiai, N'') AS nvarchar(max)))), N'') AS content,
                    tt.TenTT AS status_name,
                    COALESCE(NULLIF(nv.HoTen, N''), NULLIF(nv.MaSo, N''), N'') AS staff_name
                FROM dbo.mglbcLichSu ls
                LEFT JOIN dbo.mglbcTrangThai tt ON tt.MaTT = ls.MaTT
                LEFT JOIN dbo.NhanVien nv ON nv.MaNV = ls.MaNV
                WHERE ls.MaBC = ?
                ORDER BY ls.ID DESC
                """,
                landsoft_id,
            )
            columns = [c[0] for c in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def list_streets(self, district_code: str, keyword: str | None = None) -> list[dict]:
        """Danh sach ten duong theo quan (cho dropdown 'Tên đường' giong Landsoft lookUpDuong)."""
        code = (district_code or "").strip()
        if not code.isdigit():
            return []
        kw = (keyword or "").strip()
        with open_sql_connection() as conn:
            cursor = conn.cursor()
            if kw:
                cursor.execute(
                    """
                    SELECT TOP 50 ID, Names FROM dbo.Street
                    WHERE DistrictID = ? AND Names LIKE ?
                    ORDER BY CASE WHEN Names LIKE ? THEN 0 ELSE 1 END, Names
                    """,
                    int(code), f"%{kw}%", f"{kw}%",
                )
            else:
                cursor.execute(
                    """
                    SELECT TOP 500 ID, Names FROM dbo.Street
                    WHERE DistrictID = ? AND ISNULL(Names, N'') <> N''
                    ORDER BY Names
                    """,
                    int(code),
                )
            rows = cursor.fetchall()
            return [{"id": str(r[0]), "name": (r[1] or "").strip()} for r in rows if (r[1] or "").strip()]

    def _resolve_ward(self, ward_code: str, district_code: str) -> dict[str, Any]:
        with open_sql_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT TOP 1 MaXa, TenXa, MaHuyen
                FROM dbo.Xa
                WHERE MaXa = ? AND MaHuyen = ?
                """,
                int(ward_code),
                int(district_code),
            )
            row = cursor.fetchone()
            if not row:
                raise ValueError("Phường hoặc quận không hợp lệ trong Landsoft.")
            return self._row_to_dict(cursor, row)

    def _resolve_street_id(self, district_code: str, street_name: str | None) -> int | None:
        street_name = (street_name or "").strip()
        if not street_name:
            return None
        with open_sql_connection() as conn:
            cursor = conn.cursor()
            like = f"%{street_name}%"
            cursor.execute(
                """
                SELECT TOP 1 ID
                FROM dbo.Street
                WHERE DistrictID = ? AND (Names = ? OR Names LIKE ?)
                ORDER BY CASE WHEN Names = ? THEN 0 ELSE 1 END, LEN(Names), Names
                """,
                int(district_code),
                street_name,
                like,
                street_name,
            )
            row = cursor.fetchone()
            return int(row[0]) if row else None

    def authenticate_landsoft_user(self, username: str, password: str) -> AuthenticatedUser | None:
        with open_sql_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("EXEC dbo.NhanVien_Login @MaSo=?", username)
            row = cursor.fetchone()
            if not row:
                return None
            record = self._row_to_dict(cursor, row)

        stored_password = record.get("MatKhau") or ""
        if decrypt_landsoft_password(stored_password) != password:
            return None

        return AuthenticatedUser(
            username=record["MaSo"],
            display_name=(record.get("HoTen") or record["MaSo"]).strip(),
            auth_source="landsoft-db",
            landsoft_username=record["MaSo"],
            landsoft_user_id=int(record["MaNV"]),
            department_id=record.get("MaPB"),
            role_name=record.get("PerName"),
        )

    def get_lookups(self) -> dict:
        with open_sql_connection() as conn:
            cursor = conn.cursor()

            queries = {
                "provinces": """
                    SELECT CAST(MaTinh AS nvarchar(20)) AS code, TenTinh AS label
                    FROM dbo.Tinh
                    WHERE LTRIM(RTRIM(COALESCE(TenTinh, N''))) <> N''
                    ORDER BY CASE WHEN MaTinh = 3 THEN 0 ELSE 1 END, TenTinh
                """,
                "districts": """
                    SELECT CAST(h.MaHuyen AS nvarchar(20)) AS code,
                           h.TenHuyen AS label,
                           CAST(h.MaTinh AS nvarchar(20)) AS parent_code
                    FROM dbo.Huyen h
                    WHERE LTRIM(RTRIM(COALESCE(h.TenHuyen, N''))) <> N''
                    ORDER BY h.STT, h.TenHuyen
                """,
                "wards": """
                    SELECT code, label, parent_code
                    FROM (
                        SELECT DISTINCT
                            CAST(x.MaXa AS nvarchar(20)) AS code,
                            x.TenXa AS label,
                            CAST(x.MaHuyen AS nvarchar(20)) AS parent_code
                        FROM dbo.mglbcBanChoThue bc
                        INNER JOIN dbo.Xa x ON x.MaXa = bc.MaXa
                        WHERE bc.MaXa IS NOT NULL
                          AND x.TenXa IS NOT NULL
                          AND LTRIM(RTRIM(x.TenXa)) <> N''
                    ) AS q
                    ORDER BY q.parent_code, q.label
                """,
                "property_types": "SELECT CAST(MaLBDS AS nvarchar(20)) AS code, TenLBDS AS label FROM dbo.LoaiBDS ORDER BY STT, MaLBDS",
                "directions": "SELECT CAST(MaPhuongHuong AS nvarchar(20)) AS code, TenPhuongHuong AS label FROM dbo.PhuongHuong ORDER BY MaPhuongHuong",
                "legal_statuses": "SELECT CAST(MaPL AS nvarchar(20)) AS code, TenPL AS label FROM dbo.PhapLy ORDER BY MaPL",
                "statuses": "SELECT CAST(MaTT AS nvarchar(20)) AS code, TenTT AS label FROM dbo.mglbcTrangThai ORDER BY STT",
                "sources": "SELECT CAST(MaNguon AS nvarchar(20)) AS code, TenNguon AS label FROM dbo.mglNguon ORDER BY MaNguon",
                "grades": "SELECT CAST(MaCD AS nvarchar(20)) AS code, TenCD AS label FROM dbo.mglCapDo ORDER BY STT, MaCD",
                "road_types": "SELECT CAST(MaLD AS nvarchar(20)) AS code, TenLD AS label FROM dbo.LoaiDuong ORDER BY MaLD",
            }

            payload: dict[str, list[dict[str, Any]]] = {}
            for key, sql in queries.items():
                try:
                    cursor.execute(sql)
                    payload[key] = self._fetch_all_dicts(cursor)
                except Exception:
                    payload[key] = []
            return payload

    def list_call_log_employees(self, keyword: str | None = None, limit: int = 300) -> list[dict]:
        search = (keyword or "").strip()
        params: list[Any] = []
        keyword_clause = ""
        if search:
            keyword_clause = "AND (nv.MaSo LIKE ? OR nv.HoTen LIKE ?)"
            like = f"%{search}%"
            params.extend([like, like])

        sql = f"""
            SELECT TOP ({int(limit)})
                nv.MaNV AS employee_id,
                nv.MaSo AS employee_code,
                LTRIM(RTRIM(nv.HoTen)) AS employee_name,
                COALESCE(today_logs.today_call_count, 0) AS today_call_count,
                today_logs.latest_call_at
            FROM dbo.NhanVien nv
            OUTER APPLY (
                SELECT
                    COUNT(*) AS today_call_count,
                    MAX(x.NgayXem) AS latest_call_at
                FROM dbo.mglNhanVienXem x
                WHERE x.MaNV = nv.MaNV
                  AND x.LoaiDV = 1
                  AND x.NgayXem >= CONVERT(date, GETDATE())
                  AND x.NgayXem < DATEADD(day, 1, CONVERT(date, GETDATE()))
            ) today_logs
            WHERE nv.MaSo IS NOT NULL
              AND LTRIM(RTRIM(nv.MaSo)) <> N''
              AND nv.HoTen IS NOT NULL
              AND LTRIM(RTRIM(nv.HoTen)) <> N''
              {keyword_clause}
            ORDER BY
              COALESCE(today_logs.today_call_count, 0) DESC,
              LTRIM(RTRIM(nv.HoTen)) ASC,
              nv.MaNV ASC
        """
        with open_sql_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(sql, params)
            return self._fetch_all_dicts(cursor)

    def list_call_logs(
        self,
        employee_ids: list[int],
        start,
        end,
        after_id: int | None = None,
        limit: int = 100,
    ) -> dict:
        clauses = [
            "x.LoaiDV = 1",
            "x.NgayXem >= ?",
            "x.NgayXem <= ?",
        ]
        params: list[Any] = [start, end]

        if employee_ids:
            placeholders = ",".join("?" for _ in employee_ids)
            clauses.append(f"x.MaNV IN ({placeholders})")
            params.extend(employee_ids)

        if after_id is not None:
            clauses.append("x.ID > ?")
            params.append(after_id)

        where_clause = " AND ".join(clauses)
        select_sql = f"""
            SELECT TOP ({max(min(int(limit), 500), 1)})
                x.ID AS log_id,
                x.NgayXem AS called_at,
                nv.MaNV AS employee_id,
                nv.MaSo AS employee_code,
                LTRIM(RTRIM(nv.HoTen)) AS employee_name,
                bc.MaBC AS landsoft_id,
                bc.SoNha AS house_number,
                s.Names AS street_name,
                h.TenHuyen AS district_name,
                LTRIM(RTRIM(
                    COALESCE(bc.SoNha, N'')
                    + CASE WHEN ISNULL(bc.SoNha, N'') <> N'' AND ISNULL(s.Names, N'') <> N'' THEN N' ' ELSE N'' END
                    + COALESCE(s.Names, N'')
                )) AS address,
                CAST(COALESCE(NULLIF(bc.NgangKV, 0), NULLIF(bc.NgangXD, 0)) AS float) AS width,
                CAST(COALESCE(NULLIF(bc.DaiKV, 0), NULLIF(bc.DaiXD, 0)) AS float) AS length,
                CAST(COALESCE(NULLIF(bc.DienTich, 0), NULLIF(bc.DienTichKV, 0), NULLIF(bc.DienTichXD, 0)) AS float) AS area,
                CAST(bc.ThanhTien / 1000000000.0 AS float) AS price,
                COALESCE(
                    NULLIF(LTRIM(RTRIM(bc.DienThoaiNDD)), N''),
                    NULLIF(LTRIM(RTRIM(kh.DiDong)), N''),
                    NULLIF(LTRIM(RTRIM(kh.DiDong2)), N''),
                    NULLIF(LTRIM(RTRIM(kh.DienThoaiCT)), N'')
                ) AS owner_phone,
                bc.NgayDK AS created_at
            FROM dbo.mglNhanVienXem x
            JOIN dbo.NhanVien nv ON nv.MaNV = x.MaNV
            JOIN dbo.mglbcBanChoThue bc ON bc.MaBC = x.KeyID
            LEFT JOIN dbo.KhachHang kh ON kh.MaKH = bc.MaKH
            LEFT JOIN dbo.Street s ON s.ID = bc.StreetID
            LEFT JOIN dbo.Huyen h ON h.MaHuyen = bc.MaHuyen
            WHERE {where_clause}
            ORDER BY x.ID DESC
        """
        count_sql = f"SELECT COUNT(*) FROM dbo.mglNhanVienXem x WHERE {where_clause}"

        with open_sql_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(count_sql, params)
            total = int(cursor.fetchone()[0])
            cursor.execute(select_sql, params)
            items = self._fetch_all_dicts(cursor)
            latest_id = max((int(item["log_id"]) for item in items), default=after_id)
            return {
                "items": items,
                "total": total,
                "limit": limit,
                "after_id": after_id,
                "latest_id": latest_id,
            }

    def call_ranking(self, hours: int = 24, top: int = 15) -> dict:
        """Xep hang cac can duoc goi SDT (LoaiDV=1) nhieu nhat trong N gio qua.
        Dung cho bao cao Telegram 2 lan/ngay."""
        hours = max(min(int(hours), 168), 1)
        top = max(min(int(top), 50), 1)
        ranking_sql = f"""
            SELECT TOP ({top})
                bc.MaBC AS landsoft_id,
                COUNT(*) AS call_count,
                COUNT(DISTINCT x.MaNV) AS staff_count,
                MAX(x.NgayXem) AS last_call_at,
                MAX(bc.SoNha) AS house_number,
                MAX(s.Names) AS street_name,
                MAX(h.TenHuyen) AS district_name,
                MAX(CAST(COALESCE(NULLIF(bc.NgangKV, 0), NULLIF(bc.NgangXD, 0)) AS float)) AS width,
                MAX(CAST(COALESCE(NULLIF(bc.DaiKV, 0), NULLIF(bc.DaiXD, 0)) AS float)) AS length,
                MAX(CAST(bc.ThanhTien / 1000000000.0 AS float)) AS price,
                MAX(COALESCE(
                    NULLIF(LTRIM(RTRIM(bc.DienThoaiNDD)), N''),
                    NULLIF(LTRIM(RTRIM(kh.DiDong)), N''),
                    NULLIF(LTRIM(RTRIM(kh.DiDong2)), N''),
                    NULLIF(LTRIM(RTRIM(kh.DienThoaiCT)), N'')
                )) AS owner_phone
            FROM dbo.mglNhanVienXem x
            JOIN dbo.mglbcBanChoThue bc ON bc.MaBC = x.KeyID
            LEFT JOIN dbo.KhachHang kh ON kh.MaKH = bc.MaKH
            LEFT JOIN dbo.Street s ON s.ID = bc.StreetID
            LEFT JOIN dbo.Huyen h ON h.MaHuyen = bc.MaHuyen
            WHERE x.LoaiDV = 1
              AND x.NgayXem >= DATEADD(HOUR, -{hours}, GETDATE())
            GROUP BY bc.MaBC
            ORDER BY COUNT(*) DESC, MAX(x.NgayXem) DESC
        """
        total_sql = f"""
            SELECT COUNT(*) AS total_calls, COUNT(DISTINCT x.KeyID) AS total_houses
            FROM dbo.mglNhanVienXem x
            WHERE x.LoaiDV = 1
              AND x.NgayXem >= DATEADD(HOUR, -{hours}, GETDATE())
        """
        with open_sql_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(ranking_sql)
            items = self._fetch_all_dicts(cursor)
            cursor.execute(total_sql)
            trow = cursor.fetchone()
            total_calls = int(trow[0]) if trow else 0
            total_houses = int(trow[1]) if trow else 0
        return {"items": items, "total_calls": total_calls, "total_houses": total_houses, "hours": hours}

    def delete_property(self, landsoft_id: int, actor: AuthenticatedUser) -> dict:
        """Xoa can + lich su cua no. CHI cho xoa can do chinh nguoi dang nhap tao
        (MaNVKD trung MaNV) — tranh xoa nham hang cua nhan vien khac."""
        if not actor.landsoft_user_id:
            raise ValueError("Tài khoản không gắn với nhân viên Landsoft nên không xóa được")
        with open_sql_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT bc.MaBC, bc.MaNVKD, bc.SoNha, s.Names AS TenDuong
                FROM dbo.mglbcBanChoThue bc
                LEFT JOIN dbo.Street s ON s.ID = bc.StreetID
                WHERE bc.MaBC = ?
                """,
                landsoft_id,
            )
            row = cursor.fetchone()
            if not row:
                raise LookupError("Không tìm thấy căn này — có thể đã bị xóa trước đó")
            creator = int(row[1]) if row[1] is not None else None
            if creator != int(actor.landsoft_user_id):
                raise PermissionError("Chỉ xóa được căn do chính bạn nhập")
            address = " ".join(part for part in [(row[2] or "").strip(), (row[3] or "").strip()] if part)
            cursor.execute("DELETE FROM dbo.mglbcLichSu WHERE MaBC = ?", landsoft_id)
            cursor.execute("DELETE FROM dbo.mglbcBanChoThue WHERE MaBC = ?", landsoft_id)
            conn.commit()
        return {"message": f"Đã xóa căn {address or landsoft_id}", "landsoft_id": landsoft_id}

    # Sap xep: whitelist cung de tranh SQL injection (khong noi chuoi nguoi dung vao ORDER BY)
    _AREA_EXPR = "COALESCE(NULLIF(bc.DienTich, 0), NULLIF(bc.DienTichKV, 0), NULLIF(bc.DienTichXD, 0))"
    SORT_OPTIONS = {
        "newest": "bc.NgayCN DESC, bc.MaBC DESC",
        "price_desc": "bc.ThanhTien DESC, bc.MaBC DESC",
        "price_asc": "bc.ThanhTien ASC, bc.MaBC DESC",
        "area_desc": f"{_AREA_EXPR} DESC, bc.MaBC DESC",
        "area_asc": f"{_AREA_EXPR} ASC, bc.MaBC DESC",
    }

    def list_properties(self, filters: dict) -> tuple[list[dict], int]:
        page = max(int(filters.get("page", 1)), 1)
        page_size = max(min(int(filters.get("page_size", 20)), 5000), 1)
        offset = (page - 1) * page_size
        extra_where, where_params = self._build_where_clause(filters)
        order_by = self.SORT_OPTIONS.get((filters.get("sort") or "newest"), self.SORT_OPTIONS["newest"])

        with open_sql_connection() as conn:
            cursor = conn.cursor()
            count_sql = f"SELECT COUNT(*) {self.LIST_BASE_SQL} {extra_where}"
            cursor.execute(count_sql, where_params)
            total = int(cursor.fetchone()[0])

            list_sql = (
                f"{self.LIST_SELECT_SQL} {self.LIST_BASE_SQL} {extra_where} "
                f"ORDER BY {order_by} "
                "OFFSET ? ROWS FETCH NEXT ? ROWS ONLY"
            )
            cursor.execute(list_sql, [*where_params, offset, page_size])
            items = self._fetch_all_dicts(cursor)
            return items, total

    def get_property(self, landsoft_id: int) -> dict | None:
        with open_sql_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(self.DETAIL_SQL, landsoft_id)
            row = cursor.fetchone()
            if not row:
                return None
            result = self._row_to_dict(cursor, row)

            cursor.execute(self.NOTES_SQL, landsoft_id)
            result["notes"] = self._fetch_all_dicts(cursor)
            return result

    def update_property_status(self, landsoft_id: int, status_code: str, actor: AuthenticatedUser) -> dict:
        with open_sql_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE dbo.mglbcBanChoThue
                SET MaTT = ?, NgayCN = GETDATE(), MaNVCS = ?
                WHERE MaBC = ?
                """,
                int(status_code),
                actor.landsoft_user_id,
                landsoft_id,
            )
            if cursor.rowcount == 0:
                raise ValueError("Không tìm thấy căn để cập nhật trạng thái.")
            conn.commit()
            return {"landsoft_id": landsoft_id, "message": "Đã cập nhật trạng thái vào Landsoft"}

    def add_property_note(self, landsoft_id: int, content: str, actor: AuthenticatedUser) -> dict:
        # Ghi DUNG NHU DESKTOP: vao mglbcLichSu.DienGiai, chi noi dung nguoi dung go,
        # khong them tien to nao (desktop luu kieu 'Xuống 17,5 Tỷ', 'đã bán'...).
        with open_sql_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO dbo.mglbcLichSu (MaBC, NgayTH, MaTT, DienGiai, MaNV)
                VALUES (?, GETDATE(), NULL, ?, ?)
                """,
                landsoft_id,
                content,
                actor.landsoft_user_id,
            )
            conn.commit()
            return {"landsoft_id": landsoft_id, "message": "Đã thêm ghi chú vào Landsoft"}

    def create_property(self, payload: dict, actor: AuthenticatedUser) -> dict:
        if not actor.landsoft_user_id:
            raise ValueError("User hiện tại chưa map với nhân viên Landsoft.")

        # Xac thuc phuong/quan hop le trong Landsoft (raise neu sai) truoc khi insert
        self._resolve_ward(payload["ward_code"], payload["district_code"])
        street_id = self._resolve_street_id(payload["district_code"], payload.get("street_name"))
        total_price = self._price_to_vnd(float(payload["price"]))
        area = float(payload["area"])
        # Desktop de DienTich=0 va DonGia=0 (chi dien DienTichKV) — lam y het
        don_gia = 0
        owner_first_name, owner_last_name = self._split_owner_name(payload.get("owner_name"))
        is_sale = 0 if payload.get("listing_type") == "thue" else 1
        address_text = payload["address"].strip()
        house_number = self._extract_house_number(address_text, payload.get("street_name"))
        description = (payload.get("description") or "").strip()
        note = (payload.get("note") or "").strip()
        source_id = source_listing_id_from_url(payload.get("source_url"))
        source_url = f"https://www.chotot.com/mua-ban-nha/{source_id}.htm" if source_id else None
        # Phi moi gioi: mac dinh 1% gia ban (user co the doi tren form nhu Landsoft)
        ty_le_mg = float(payload.get("brokerage_percent") or 1.0)
        phi_mg = round(total_price * ty_le_mg / 100.0, 4)

        with open_sql_connection() as conn:
            conn.autocommit = False
            cursor = conn.cursor()
            try:
                # SDT da co khach -> dung lai khach cu, KHONG tao ban ghi trung
                customer_id = None
                phone_digits = "".join(ch for ch in (payload.get("contact_phone") or "") if ch.isdigit())
                if len(phone_digits) >= 9:
                    cursor.execute(
                        f"SELECT TOP 1 MaKH FROM dbo.KhachHang WHERE {self._norm_phone_sql('DiDong')} = ? ORDER BY MaKH DESC",
                        phone_digits,
                    )
                    existing = cursor.fetchone()
                    if existing:
                        customer_id = int(existing[0])
                        # Giu dung format SDT nguoi dung vua go (dau cham...) nhu Landsoft
                        typed_phone = (payload.get("contact_phone") or "").strip()
                        if typed_phone:
                            cursor.execute(
                                "UPDATE dbo.KhachHang SET DiDong = ? WHERE MaKH = ?",
                                typed_phone, customer_id,
                            )
                if customer_id is None:
                    cursor.execute(
                        """
                    DECLARE @t TABLE (MaKH int);
                    INSERT INTO dbo.KhachHang (
                        HoKH, TenKH, DiDong, DiDong2, Email, DiaChi, MaXa, MaHuyen, MaTinh, MaNV, IsPersonal, NgayDangKy
                    )
                    OUTPUT inserted.MaKH INTO @t(MaKH)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, GETDATE());
                    SELECT TOP 1 MaKH FROM @t;
                    """,
                        owner_first_name,
                        owner_last_name,
                        payload.get("contact_phone") or "",
                        payload.get("owner_phone2") or "",
                        payload.get("owner_email") or "",
                        (payload.get("owner_address") or address_text),
                        int(payload["ward_code"]),
                        int(payload["district_code"]),
                        int(payload.get("province_code") or 3),
                        actor.landsoft_user_id,
                    )
                    customer_row = self._fetch_first_result(cursor)
                    if not customer_row:
                        raise RuntimeError("Không tạo được khách hàng chủ nhà trong Landsoft.")
                    customer_id = int(customer_row[0])

                cursor.execute(
                    """
                    DECLARE @t TABLE (MaBC int);
                    INSERT INTO dbo.mglbcBanChoThue (
                        NgayDK, ThoiHan, MaTT, MaKH, MaNVKD, MaNVCS, TyLeHH, MaNVKT, IsBan,
                        KyHieu, MaLBDS, MaDA, DienTich, DonGia, ThanhTien, GiaGoc, MaLT, MaDVT,
                        GiaText, DuongRong, PhongKhach, PhongNgu, PhongTam, SoTang, DienGiai,
                        ChiaSe, SoNha, DiaChi, DiaChiKD, MaHuyen, TyLeMG, PhiMG, MaHuong, MaPL,
                        MaLD, DienTichKV, NgangKV, DaiKV, SauKV, DienTichXD, NgangXD, DaiXD, SauXD,
                        NoiBat, NgayCN, MaCD, MaNguon, ThuongLuong, ChinhChu, KichHoat, NgayKH,
                        HoTenNDD, DienThoaiNDD, HoTenNTG, MaKG, StreetID, MaXa, LinkSource, TieuDe,
                        NoiDung, MaNVQL, Huong, TangHam, TangLung, SanThuong, ShowWeb, LoaiPMG,
                        SoHongID, NoteDoiGia, NoteDaBan
                    )
                    OUTPUT inserted.MaBC INTO @t(MaBC)
                    VALUES (
                        GETDATE(), 0, ?, ?, ?, ?, 0, ?, ?,
                        N'', ?, NULL, ?, ?, ?, ?, 1, 1,
                        ?, ?, ?, ?, ?, ?, ?,
                        0, ?, ?, ?, ?, ?, ?, ?, ?,
                        ?, ?, ?, ?, ?, 0, 0, 0, 0,
                        NULL, GETDATE(), ?, ?, ?, ?, 1, GETDATE(),
                        N'', ?, NULL, NULL, ?, ?, ?, ?,
                        ?, NULL, N'', ?, ?, ?, NULL, N'%',
                        NULL, NULL, NULL
                    );
                    SELECT TOP 1 MaBC FROM @t;
                    """,
                    int(payload["status_code"]),
                    customer_id,
                    actor.landsoft_user_id,
                    actor.landsoft_user_id,
                    actor.landsoft_user_id,
                    is_sale,
                    int(payload["property_type_code"]),
                    0,
                    don_gia,
                    total_price,
                    self._price_to_vnd(float(payload.get("original_price") or 0)),
                    self._format_price_text(float(payload["price"])),
                    float(payload.get("road_width") or 0),
                    int(payload.get("living_rooms") or 0),
                    int(payload.get("bedrooms") or 0),
                    int(payload.get("bathrooms") or 0),
                    int(payload.get("floors") or 0),
                    description,
                    house_number,
                    None,
                    None,
                    int(payload["district_code"]),
                    ty_le_mg,
                    phi_mg,
                    int(payload.get("direction_code") or 0),
                    int(payload.get("legal_status_code") or 1),
                    int(payload.get("road_type_code") or 3),
                    area,
                    float(payload.get("width") or 0),
                    float(payload.get("length") or 0),
                    float(payload.get("back_width") or 0),
                    int(payload.get("grade_code") or 2),
                    int(payload["source_code"]),
                    1 if payload.get("negotiable") else 0,
                    1 if payload.get("direct_owner") else 0,
                    "",
                    street_id,
                    int(payload["ward_code"]),
                    source_url,
                    (payload.get("title") or "").strip(),
                    None,
                    1 if payload.get("has_basement") else 0,
                    1 if payload.get("has_mezzanine") else 0,
                    1 if payload.get("has_terrace") else 0,
                )
                property_row = self._fetch_first_result(cursor)
                if not property_row:
                    raise RuntimeError("Không tạo được căn mới trong Landsoft.")
                landsoft_id = int(property_row[0])

                # Lich su thuc hien: Landsoft luon ghi dong "Thêm sản phẩm" khi tao can
                cursor.execute(
                    """
                    INSERT INTO dbo.mglbcLichSu (MaBC, NgayTH, MaTT, DienGiai, MaNV)
                    VALUES (?, GETDATE(), NULL, N'Thêm sản phẩm', ?)
                    """,
                    landsoft_id,
                    actor.landsoft_user_id,
                )

                if note:
                    # Giong desktop: ghi chu vao mglbcLichSu.DienGiai, khong tien to
                    cursor.execute(
                        """
                        INSERT INTO dbo.mglbcLichSu (MaBC, NgayTH, MaTT, DienGiai, MaNV)
                        VALUES (?, GETDATE(), NULL, ?, ?)
                        """,
                        landsoft_id,
                        note,
                        actor.landsoft_user_id,
                    )

                conn.commit()
                return {"landsoft_id": landsoft_id, "message": "Đã tạo nhà mới vào Landsoft"}
            except Exception:
                conn.rollback()
                raise
