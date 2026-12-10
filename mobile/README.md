# Landsoft Mobile App

## Man hinh v1

- Dang nhap
- Kho hang
- Chi tiet can
- Nhap nha moi
- Lich su thao tac gan day

## Chay local

```powershell
cd D:\12. Tools\anthitphanmem\landsoft-mobile\mobile
Copy-Item .env.example .env
npm install
npx expo start --tunnel
```

## Build APK tro thang toi backend server

```powershell
cd D:\12. Tools\anthitphanmem\landsoft-mobile
powershell -NoProfile -ExecutionPolicy Bypass -File .\runtime\build_server_apk.ps1 -ServerApiBaseUrl "https://backend-cua-ban/api/v1"
```

Script nay dong thang `EXPO_PUBLIC_API_BASE_URL` vao APK release. Khong nen de fallback tro ve IP laptop.

## Mã kết nối HomeApp

Kỹ thuật có thể cấp địa chỉ HTTPS của máy chủ HomeApp, chẳng hạn `https://homeapp.example.com/api/v1`, hoặc JSON có trường `api_base_url` ở dạng văn bản hay Base64.

Người dùng dán mã ở màn hình đăng nhập và chọn **Kiểm tra và kết nối**. HomeApp gọi `/ready` để xác nhận máy chủ kết nối được với Landsoft trước khi lưu địa chỉ mới. Sau đó người dùng đăng nhập vào máy chủ đã chọn.
