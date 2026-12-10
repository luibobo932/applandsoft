import { parseConnectionCode, verifyHomeAppConnection } from "../connectionRecovery";

describe("HomeApp connection code", () => {
  const endpoint = "https://homeapp.example.com/api/v1";

  it("recognizes the backend address, configured value or encoded JSON", () => {
    const json = JSON.stringify({ api_base_url: endpoint });
    expect(parseConnectionCode(" https://HOMEAPP.example.com/ ")).toBe(endpoint);
    expect(parseConnectionCode(`EXPO_PUBLIC_API_BASE_URL=${endpoint}`)).toBe(endpoint);
    expect(parseConnectionCode(json)).toBe(endpoint);
    expect(parseConnectionCode(btoa(json))).toBe(endpoint);
  });

  it.each([
    "123496",
    "http://homeapp.example.com",
    "https://someone:password@homeapp.example.com/api/v1",
    "https://homeapp.example.com/api/v1?token=secret-example",
    "https://homeapp.example.com/unrelated",
  ])("rejects an invalid connection code", (value) => {
    expect(() => parseConnectionCode(value)).toThrow(/HTTPS/);
  });

  it("checks readiness without sending credentials", async () => {
    const response = { ok: true, json: async () => ({ ok: true, mode: "landsoft-sql" }) };
    const fetchMock = jest.spyOn(globalThis, "fetch").mockResolvedValue(response as Response);
    try {
      await verifyHomeAppConnection(endpoint);
      expect(fetchMock).toHaveBeenCalledWith(
        "https://homeapp.example.com/ready",
        expect.objectContaining({ headers: { Accept: "application/json" } })
      );
      expect(fetchMock.mock.calls[0][1]).not.toHaveProperty("body");

      fetchMock.mockResolvedValueOnce({ ok: false, status: 503 } as Response);
      await expect(verifyHomeAppConnection(endpoint)).rejects.toThrow(/chưa kết nối/);
    } finally {
      fetchMock.mockRestore();
    }
  });
});
