# Landsoft Mobile Backend

Backend FastAPI cho app Android Landsoft doc lap.

## Trang thai hien tai

- Da noi DB Landsoft that.
- Da xac thuc user Landsoft that qua `dbo.NhanVien_Login`.
- Da doc kho hang that tu `dbo.mglbcBanChoThue`.
- Da verify write path that:
  - cap nhat trang thai
  - them ghi chu
  - tao nha moi
- Contract test stub: `6 passed`

## Chay local

```powershell
cd D:\12. Tools\anthitphanmem\landsoft-mobile\backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Mac dinh repo co the chay bang `stub gateway`, nhung file `.env` hien tai da duoc cau hinh de noi DB Landsoft that.

## Bien moi truong chinh

```text
USE_STUB_GATEWAY=false
SQL_DRIVER=SQL Server                # local Windows hien tai
SQL_SERVER=<server>
SQL_PORT=14338
SQL_DATABASE=<database>
SQL_USERNAME=<username>
SQL_PASSWORD=<password>
SQL_ENCRYPT=yes                      # ma hoa duong truyen (TLS)
SQL_TRUST_SERVER_CERT=yes            # chap nhan cert self-signed cua SQL noi bo
```

Neu deploy len Linux/container, dung:

```text
SQL_DRIVER=ODBC Driver 18 for SQL Server
```

## Deploy cloud

Repo da co san:

- `Dockerfile`: image Python + ODBC Driver 18
- `.dockerignore`
- [`render.yaml`](../render.yaml): cấu hình deploy lên Render, dùng cổng SQL `14338` của LandSoft.

Đặt `SQL_SERVER` là tên máy chủ và `SQL_PORT` là cổng tương ứng. Có thể đối chiếu hai giá trị trong trường `ServerName` của `user.config` mà LandSoft Desktop đang sử dụng. Trên dịch vụ Render đã tạo, kiểm tra `SQL_SERVER` trong mục Environment và xác nhận Render kết nối được tới đúng máy chủ ở cổng `14338`.

- `GET /health` trả HTTP `200` khi tiến trình API đang chạy.
- `GET /ready` trả HTTP `200` với `mode=landsoft-sql` sau khi phép kiểm tra `SELECT 1` thành công.

## Tra địa chỉ cho bot Telegram

Endpoint `POST /api/v1/properties/listing-address-lookup` tra địa chỉ và số chủ đã lưu bằng truy vấn chỉ đọc. Với bot chạy GitHub Actions, đặt `LANDSOFT_LISTING_TRUSTED_GITHUB_WORKFLOW` trên backend theo dạng `<repository_id>:<workflow_ref>`, gồm cả nhánh đích. Backend xác minh chữ ký và chỉ chấp nhận lần chạy theo lịch hoặc được kích hoạt thủ công bằng runner của GitHub.

Với bot chạy trên laptop, đặt cùng `LANDSOFT_LISTING_LOOKUP_TOKEN` trên backend và trong `.env` của bot. Khi cả hai biến đều trống, endpoint trả về HTTP 503.

## Discovery note

Tai lieu mapping noi bo:

- `docs/LANDSOFT_MGL_DISCOVERY.md`
