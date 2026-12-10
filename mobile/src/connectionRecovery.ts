const httpsHomeAppUrl = /^https:\/\/[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?(?::[0-9]{1,5})?(?:\/api\/v1)?\/?$/i;
const connectionError = "Mã kết nối cần chứa địa chỉ HTTPS của máy chủ HomeApp.";

function readAddress(value: string): string {
  if (value.startsWith("{")) {
    try {
      const payload = JSON.parse(value);
      const url = payload?.api_base_url ?? payload?.apiBaseUrl;
      return typeof url === "string" ? url.trim() : "";
    } catch {
      return "";
    }
  }
  return value.replace(/^EXPO_PUBLIC_API_BASE_URL\s*=\s*/i, "");
}

export function parseConnectionCode(code: string): string {
  const value = code.trim();
  if (!value || value.length > 2048) throw new Error(connectionError);
  let address = readAddress(value);
  if (!httpsHomeAppUrl.test(address) && /^[a-z0-9+/_-]+={0,2}$/i.test(value)) {
    try {
      address = readAddress(atob(value.replaceAll("-", "+").replaceAll("_", "/")).trim());
    } catch {
      throw new Error(connectionError);
    }
  }
  if (!httpsHomeAppUrl.test(address)) throw new Error(connectionError);
  const host = address.replace(/^https:\/\//i, "").replace(/(?:\/api\/v1)?\/?$/i, "").toLowerCase();
  return `https://${host}/api/v1`;
}

export async function verifyHomeAppConnection(apiBaseUrl: string): Promise<void> {
  const url = apiBaseUrl.replace(/\/api\/v1$/, "/ready");
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 45000);
  try {
    const response = await fetch(url, {
      headers: { Accept: "application/json" },
      redirect: "error",
      signal: controller.signal,
    });
    if (!response.ok) throw new Error();
    const payload = await response.json();
    if (payload?.ok !== true || payload.mode !== "landsoft-sql") throw new Error();
  } catch {
    throw new Error("Máy chủ trong mã chưa kết nối được với Landsoft. Anh có thể kiểm tra mã hoặc thử lại sau.");
  } finally {
    clearTimeout(timer);
  }
}
