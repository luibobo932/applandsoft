import AsyncStorage from "@react-native-async-storage/async-storage";
import * as Clipboard from "expo-clipboard";
import { StatusBar } from "expo-status-bar";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ActivityIndicator, Alert, BackHandler, Platform, SafeAreaView, Text, ToastAndroid } from "react-native";

import {
  ApiError,
  fetchActivity,
  fetchLookups,
  fetchMe,
  fetchProperties,
  fetchPropertyDetail,
  login,
  registerUnauthorizedHandler,
} from "./src/api";
import { BOOT_TIMEOUT_MESSAGE, isTransientBootFailure } from "./src/bootFailure";
import { defaultApiBaseUrl, getApiBaseUrl, normalizeApiBaseUrl, setApiBaseUrl } from "./src/config";
import { parseConnectionCode, verifyHomeAppConnection } from "./src/connectionRecovery";
import { AppHeader, LandsoftDrawer, LandsoftView } from "./src/components/shared";
import {
  cacheLookups,
  cacheProperties,
  clearOfflineCache,
  isDefaultFilters,
  loadOfflineCache,
} from "./src/offlineCache";
import { QUICK_ACCOUNTS, findQuickAccount } from "./src/quickAccounts";
import {
  SavedAccount,
  forgetAccount,
  loadSavedAccounts,
  rememberAccount,
  sameUser,
  seedAccounts,
  updateAccountToken,
} from "./src/savedAccounts";
import { LoginScreen } from "./src/screens/LoginScreen";
import { PropertyListScreen } from "./src/screens/PropertyListScreen";
import { PropertyDetailScreen } from "./src/screens/PropertyDetailScreen";
import { LandsoftFormScreen } from "./src/screens/LandsoftFormScreen";
import { ActivityScreen } from "./src/screens/ActivityScreen";
import { CallLogsScreen } from "./src/screens/CallLogsScreen";
import { CustomersScreen } from "./src/screens/CustomersScreen";
import { EmployeesScreen } from "./src/screens/EmployeesScreen";
import { KingLandScreen } from "./src/screens/KingLandScreen";
import { LandsoftWorkspaceScreen } from "./src/screens/LandsoftWorkspaceScreen";
import { styles } from "./src/styles";
import {
  cleanDisplayText,
  isAndroidEmulatorRuntime,
  isConnectivityFailure,
  normalizeApiError,
} from "./src/utils";
import {
  ActivityItem,
  CurrentUser,
  LoginPayload,
  LookupCollections,
  PropertyCreatePayload,
  PropertyFilters,
  PropertySummary,
} from "./src/types";

const SESSION_KEY = "landsoft_mobile_session";
const CREDS_KEY = "landsoft_mobile_creds";
const CREATE_DRAFT_KEY = "landsoft_mobile_create_draft";
const API_BASE_URL_KEY = "landsoft_mobile_api_base_url";
const CONNECTION_API_BASE_URL_KEY = "landsoft_mobile_confirmed_connection";
// Co "nguoi dung tu bam Dang xuat": chan tu dang nhap lai bang tai khoan cau hinh san
// o lan mo app ke tiep. Xoa co ngay khi dang nhap/doi tai khoan thanh cong.
const LOGGED_OUT_KEY = "landsoft_mobile_logged_out";
const DEBUG_AUTO_LOGIN_USER = process.env.EXPO_PUBLIC_DEBUG_AUTO_LOGIN_USER?.trim();
const DEBUG_AUTO_LOGIN_PASSWORD = process.env.EXPO_PUBLIC_DEBUG_AUTO_LOGIN_PASSWORD?.trim();
const EMULATOR_API_BASE_URL = process.env.EXPO_PUBLIC_DEBUG_EMULATOR_API_BASE_URL?.trim() ?? "";
// Kiem tra token cu: cho ngan thoi, vi het gio van vao duoc app bang phien da luu.
const SESSION_CHECK_TIMEOUT_MS = 8000;
// Tu dang nhap lai: phai cho lau bang backend, khong co duong lui nao khac.
// Render goi re ngu sau ~15 phut khong ai dung, thuc day mat 30-50s.
const AUTO_LOGIN_TIMEOUT_MS = 50000;
// Sau ngan nay ma chua xong thi noi cho nguoi dung biet la dang doi may chu, khong phai treo.
const SLOW_BOOT_HINT_MS = 6000;
// Man hinh goc: bam Back o day mot lan nua moi thoat app
const HOME_TAB: LandsoftView = "properties";
const EXIT_HINT_WINDOW_MS = 2000;

type SessionState = {
  token: string;
  user: CurrentUser;
};

const emptyDraft: PropertyCreatePayload = {
  title: "",
  address: "",
  district_code: "",
  ward_code: "",
  property_type_code: "",
  status_code: "",
  source_code: "",
  street_name: "",
  owner_name: "",
  contact_phone: "",
  price: 0,
  area: 0,
  width: 0,
  length: 0,
  road_width: 0,
  floors: 0,
  bedrooms: 0,
  bathrooms: 0,
  living_rooms: 0,
  legal_status_code: "",
  direction_code: "",
  grade_code: "",
  negotiable: false,
  direct_owner: false,
  description: "",
  note: "",
  listing_type: "ban",
};

const emptyLookups: LookupCollections = {
  districts: [],
  wards: [],
  property_types: [],
  directions: [],
  legal_statuses: [],
  statuses: [],
  sources: [],
  grades: [],
  road_types: [],
  provinces: [],
};

function withBootTimeout<T>(promise: Promise<T>, timeoutMs: number): Promise<T> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error(BOOT_TIMEOUT_MESSAGE)), timeoutMs);
    promise.then(
      (value) => {
        clearTimeout(timer);
        resolve(value);
      },
      (error) => {
        clearTimeout(timer);
        reject(error);
      }
    );
  });
}

const emptyFilters: PropertyFilters = {
  keyword: "",
  district: "",
  ward: "",
  status: "",
  price_min: undefined,
  price_max: undefined,
  area_min: undefined,
  area_max: undefined,
  sort: "newest",
  page: 1,
  page_size: 50,
};

function getPreferredApiBaseUrl(storedApiBaseUrl?: string | null, confirmedUrl?: string | null): string {
  // Chi ban dev moi duoc phep doi sang backend laptop tren emulator.
  if (__DEV__ && EMULATOR_API_BASE_URL && isAndroidEmulatorRuntime()) {
    if (storedApiBaseUrl?.trim()) {
      return setApiBaseUrl(storedApiBaseUrl);
    }
    return setApiBaseUrl(EMULATOR_API_BASE_URL);
  }
  if (confirmedUrl) {
    try {
      return setApiBaseUrl(parseConnectionCode(confirmedUrl));
    } catch {
      // Khong dung lai dia chi luu khong hop le.
    }
  }
  return setApiBaseUrl(defaultApiBaseUrl);
}

export default function App() {
  const [booting, setBooting] = useState(true);
  const [slowBoot, setSlowBoot] = useState(false);
  const [loginLoading, setLoginLoading] = useState(false);
  const [session, setSession] = useState<SessionState | null>(null);
  const [lookups, setLookups] = useState<LookupCollections>(emptyLookups);
  const [properties, setProperties] = useState<PropertySummary[]>([]);
  const [propertyTotal, setPropertyTotal] = useState(0);
  const [activityItems, setActivityItems] = useState<ActivityItem[]>([]);
  const [filters, setFilters] = useState<PropertyFilters>(emptyFilters);
  const [selectedPropertyId, setSelectedPropertyId] = useState<number | null>(null);
  const [activeTab, setActiveTab] = useState<LandsoftView>("properties");
  const [propertyLoading, setPropertyLoading] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [activityLoading, setActivityLoading] = useState(false);
  const [draft, setDraft] = useState<PropertyCreatePayload>(emptyDraft);
  const [savingDraft, setSavingDraft] = useState(false);
  const [apiBaseUrlInput, setApiBaseUrlInput] = useState(() => getPreferredApiBaseUrl());
  const [loginConnectionFailed, setLoginConnectionFailed] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [savedAccounts, setSavedAccounts] = useState<SavedAccount[]>([]);

  // Ket thuc phien. PHAI phan biet hai truong hop:
  //  - "manual": nguoi dung tu bam Dang xuat -> dat co de lan mo app sau hien man
  //    dang nhap, va xoa sach du lieu kho hang con dinh tren may.
  //  - "expired": token het han (12h) nen backend tra 401 -> KHONG dat co, de app
  //    tu dang nhap lai bang tai khoan cau hinh san nhu truoc; dat co o day se lam
  //    hong han tinh nang "mo app la vao thang" moi khi token het han.
  const endSession = useCallback(async (reason: "manual" | "expired") => {
    await AsyncStorage.multiRemove([SESSION_KEY, CREDS_KEY]);
    if (reason === "manual") {
      await AsyncStorage.setItem(LOGGED_OUT_KEY, "1");
      await clearOfflineCache();
    }
    setSession(null);
    setProperties([]);
    setPropertyTotal(0);
    setActivityItems([]);
    setSelectedPropertyId(null);
    setActiveTab(HOME_TAB);
  }, []);

  const handleLogout = useCallback(() => endSession("manual"), [endSession]);

  // Register 401 handler once so any expired token auto-logs out
  useEffect(() => {
    registerUnauthorizedHandler(() => {
      void endSession("expired");
    });
  }, [endSession]);

  const title = useMemo(() => {
    if (activeTab === "workspace") {
      return "HomeApp";
    }
    if (selectedPropertyId && activeTab === "properties") {
      return "Chi tiết căn";
    }
    if (activeTab === "create") {
      return "Nhập nhà mới";
    }
    if (activeTab === "activity") {
      return "Lịch sử";
    }
    if (activeTab === "callLogs") {
      return "Theo dõi gọi SĐT";
    }
    if (activeTab === "customers") {
      return "Khách hàng";
    }
    if (activeTab === "employees") {
      return "Nhân viên";
    }
    return "Kho hàng";
  }, [activeTab, selectedPropertyId]);

  const saveDraft = useCallback(async (nextDraft: PropertyCreatePayload) => {
    setSavingDraft(true);
    try {
      await AsyncStorage.setItem(CREATE_DRAFT_KEY, JSON.stringify(nextDraft));
    } finally {
      setSavingDraft(false);
    }
  }, []);

  const updateDraft = useCallback(
    (patch: Partial<PropertyCreatePayload>) => {
      setDraft((current) => {
        const next = { ...current, ...patch };
        void saveDraft(next);
        return next;
      });
    },
    [saveDraft]
  );

  const hydrateSession = useCallback(async () => {
    try {
      const [storedSession, storedDraft, storedApiBaseUrl, confirmedUrl] = await Promise.all([
        AsyncStorage.getItem(SESSION_KEY),
        AsyncStorage.getItem(CREATE_DRAFT_KEY),
        AsyncStorage.getItem(API_BASE_URL_KEY),
        AsyncStorage.getItem(CONNECTION_API_BASE_URL_KEY),
      ]);
      setApiBaseUrlInput(getPreferredApiBaseUrl(storedApiBaseUrl, confirmedUrl));
      setSavedAccounts(await seedAccounts(QUICK_ACCOUNTS).catch(() => []));
      const [storedCreds, loggedOutFlag] = await Promise.all([
        AsyncStorage.getItem(CREDS_KEY),
        AsyncStorage.getItem(LOGGED_OUT_KEY),
      ]);
      const userLoggedOut = loggedOutFlag === "1";

      let activeSession: SessionState | null = null;

      // 1. Dung lai phien da luu neu token con han
      let savedSession: SessionState | null = null;
      try {
        savedSession = storedSession ? (JSON.parse(storedSession) as SessionState) : null;
      } catch {
        savedSession = null;
      }

      if (savedSession?.token) {
        try {
          const currentUser = await withBootTimeout(
            fetchMe(savedSession.token),
            SESSION_CHECK_TIMEOUT_MS
          );
          activeSession = { token: savedSession.token, user: currentUser };
        } catch (error) {
          if (isTransientBootFailure(error) && savedSession.user) {
            // Backend chua thuc day: vao thang app bang phien cu (kem du lieu cache)
            // thay vi bat nguoi dung ngoi nhin man hinh cho. Neu token hong that thi
            // request dau tien se tra 401 va app tu dang nhap lai.
            activeSession = savedSession;
          } else {
            // Backend tra loi that (token het han) -> bo phien, xuong buoc 2 dang nhap lai
            await AsyncStorage.removeItem(SESSION_KEY);
          }
        }
      }

      // 2. Khong co phien hoac token het han -> tu dang nhap lai.
      //    Nguoi dung vua bam "Dang xuat" thi KHONG tu dang nhap, phai hien man hinh dang nhap.
      if (!activeSession && !userLoggedOut) {
        const savedCreds = storedCreds ? JSON.parse(storedCreds) : null;
        // Thu tu uu tien de "mo app la vao thang":
        //   1. Tai khoan dung lan cuoi (khong bi keo ve tai khoan khac)
        //   2. Tai khoan dau tien trong cau hinh .env
        const useQuickAccounts = getApiBaseUrl() === defaultApiBaseUrl;
        const lastUsed = useQuickAccounts ? findQuickAccount(savedCreds?.username) : undefined;
        const creds =
          savedCreds?.username && savedCreds?.password
            ? savedCreds
            : lastUsed ?? (useQuickAccounts ? QUICK_ACCOUNTS[0] : null);
        const username = creds?.username;
        const password = creds?.password;
        if (username && password) {
          try {
            const response = await withBootTimeout(
              login({ username, password }),
              AUTO_LOGIN_TIMEOUT_MS
            );
            activeSession = { token: response.access_token, user: response.user };
            await AsyncStorage.setItem(SESSION_KEY, JSON.stringify(activeSession));
          } catch (error) {
            // Chi quen tai khoan khi backend that su TU CHOI (sai mat khau).
            // Mat mang / may chu dang ngu thi giu nguyen de lan mo sau con tu vao duoc.
            if (isTransientBootFailure(error)) {
              setLoginConnectionFailed(true);
            } else {
              await AsyncStorage.removeItem(CREDS_KEY);
            }
          }
        }
      }

      if (activeSession) {
        // Hien ngay du lieu cua lan mo truoc de khong phai ngoi cho backend Render "thuc day".
        // Mang ve toi dau se ghi de tu dong.
        const cached = await loadOfflineCache();
        if (cached) {
          if (cached.lookups) {
            setLookups({ ...emptyLookups, ...cached.lookups });
          }
          if (cached.properties.length > 0) {
            setProperties(cached.properties);
            setPropertyTotal(cached.total);
          }
        }
        setSession(activeSession);
      }
      if (storedDraft) {
        setDraft({ ...emptyDraft, ...JSON.parse(storedDraft) });
      }
    } catch {
      await AsyncStorage.removeItem(SESSION_KEY);
    } finally {
      setBooting(false);
    }
  }, []);

  useEffect(() => {
    void hydrateSession();
  }, [hydrateSession]);

  // Khoi dong lau (backend Render dang thuc day) -> doi chu de nguoi dung biet
  // la dang cho may chu chu khong phai app treo.
  useEffect(() => {
    if (!booting) {
      setSlowBoot(false);
      return;
    }
    const timer = setTimeout(() => setSlowBoot(true), SLOW_BOOT_HINT_MS);
    return () => clearTimeout(timer);
  }, [booting]);

  const persistApiBaseUrl = useCallback(async (nextValue: string) => {
    const normalized = normalizeApiBaseUrl(nextValue);
    if (normalized === defaultApiBaseUrl) {
      await AsyncStorage.removeItem(API_BASE_URL_KEY);
    } else {
      await AsyncStorage.setItem(API_BASE_URL_KEY, normalized);
    }
    setApiBaseUrl(normalized);
    setApiBaseUrlInput(normalized);
    return normalized;
  }, []);

  const loadLookups = useCallback(async (token: string) => {
    const data = await fetchLookups(token);
    // Merge with emptyLookups so any missing key keeps its default []
    const merged = { ...emptyLookups, ...data };
    setLookups(merged);
    void cacheLookups(merged);
  }, []);

  // Theo doi so can da tai de tinh trang ke tiep ma khong can dua properties vao deps
  const loadedCountRef = useRef(0);

  const loadProperties = useCallback(
    async (token: string, nextFilters: PropertyFilters, silent = false) => {
      setPropertyLoading(true);
      try {
        const response = await fetchProperties(token, nextFilters);
        setProperties(response.items);
        setPropertyTotal(response.total);
        if (isDefaultFilters(nextFilters)) {
          void cacheProperties(response.items, response.total);
        }
      } catch (error) {
        // Lan tu lam moi ngay sau khi mo app: mat mang / may chu chua day thi im lang,
        // danh sach cache van con day du. Chi bao loi khi nguoi dung tu bam tim/tai lai.
        if (silent && isTransientBootFailure(error)) {
          return;
        }
        Alert.alert("Không tải được kho hàng", normalizeApiError(error));
      } finally {
        setPropertyLoading(false);
      }
    },
    []
  );

  useEffect(() => {
    loadedCountRef.current = properties.length;
  }, [properties.length]);

  // LIVE SEARCH theo SDT chu nha: go du >=4 so -> tu hien ket qua o duoi (debounce 450ms),
  // khong can bam nut tim. Xoa het -> tro ve danh sach day du.
  const prevPhoneRef = useRef<string>("");
  useEffect(() => {
    if (!session) return;
    const digits = (filters.phone ?? "").replace(/\D/g, "");
    const prev = prevPhoneRef.current;
    prevPhoneRef.current = filters.phone ?? "";
    const shouldSearch = digits.length >= 4 || (digits.length === 0 && prev !== "");
    if (!shouldSearch) return;
    const timer = setTimeout(() => {
      void loadProperties(session.token, { ...filters, page: 1 });
    }, 450);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filters.phone, session, loadProperties]);

  // Cuon toi dau tai toi do: lay trang ke tiep va noi vao danh sach
  const handleLoadMore = useCallback(async () => {
    if (!session || loadingMore || propertyLoading) {
      return;
    }
    const loaded = loadedCountRef.current;
    if (loaded === 0 || loaded >= propertyTotal) {
      return;
    }
    const pageSize = filters.page_size ?? 50;
    const nextPage = Math.floor(loaded / pageSize) + 1;
    setLoadingMore(true);
    try {
      const response = await fetchProperties(session.token, { ...filters, page: nextPage });
      setProperties((prev) => {
        const seen = new Set(prev.map((item) => item.landsoft_id));
        const fresh = response.items.filter((item) => !seen.has(item.landsoft_id));
        return [...prev, ...fresh];
      });
      setPropertyTotal(response.total);
    } catch (error) {
      Alert.alert("Không tải thêm được", normalizeApiError(error));
    } finally {
      setLoadingMore(false);
    }
  }, [filters, loadingMore, propertyLoading, propertyTotal, session]);

  const loadActivity = useCallback(async (token: string, silent = false) => {
    setActivityLoading(true);
    try {
      const response = await fetchActivity(token);
      setActivityItems(response);
    } catch (error) {
      if (silent && isTransientBootFailure(error)) {
        return;
      }
      Alert.alert("Không tải được lịch sử", normalizeApiError(error));
    } finally {
      setActivityLoading(false);
    }
  }, []);

  // Lam moi ngay sau khi mo app: chay ngam, khong bat nguoi dung tat hop thoai loi
  // khi may chu chua thuc day hoac dien thoai dang mat song.
  const refreshAuthenticatedData = useCallback(
    async (token: string, nextFilters: PropertyFilters) => {
      await Promise.all([
        loadLookups(token).catch(() => undefined),
        loadProperties(token, nextFilters, true),
        loadActivity(token, true),
      ]);
    },
    [loadActivity, loadLookups, loadProperties]
  );

  // ===== Chuyen nhanh tai khoan (menu 3 gach) =====
  // KHONG co mat khau nao trong APK. App chi nho nhung tai khoan da tung dang nhap
  // TREN MAY NAY. Doi tai khoan = dung lai phien da luu -> tuc thi, khong can go gi.
  const [switchingAccount, setSwitchingAccount] = useState<string | null>(null);
  const [addingAccount, setAddingAccount] = useState(false);

  const applySession = useCallback(async (nextSession: SessionState, password?: string) => {
    await AsyncStorage.setItem(SESSION_KEY, JSON.stringify(nextSession));
    // Da dang nhap lai -> go co "tu bam Dang xuat" de lan sau mo app vao thang
    await AsyncStorage.removeItem(LOGGED_OUT_KEY);
    if (password) {
      await AsyncStorage.setItem(
        CREDS_KEY,
        JSON.stringify({
          username: nextSession.user.landsoft_username ?? nextSession.user.username,
          password,
        })
      );
    }
    setSavedAccounts(await rememberAccount(nextSession.user, nextSession.token, password));
    setSelectedPropertyId(null);
    setSession(nextSession);
  }, []);

  const handleSwitchAccount = useCallback(
    async (account: SavedAccount) => {
      const current = session?.user.landsoft_username ?? session?.user.username;
      if (sameUser(current, account.username)) {
        return;
      }
      setSwitchingAccount(account.username);
      try {
        // 1) Thu dung lai phien da luu — nhanh nhat, khong can dang nhap lai
        if (account.token) {
          try {
            const user = await fetchMe(account.token);
            // Truyen ca password de CREDS_KEY tro sang tai khoan nay — mo lai app
            // se vao dung tai khoan vua chuyen, khong bi keo ve tai khoan cu.
            await applySession({ token: account.token, user }, account.password);
            return;
          } catch {
            // phien het han (12h) -> sang buoc 2
          }
        }

        // 2) Con nho mat khau tren may -> tu dang nhap lai, van khong phai go
        if (account.password) {
          const response = await login({ username: account.username, password: account.password });
          setSavedAccounts(await updateAccountToken(account.username, response.access_token));
          await applySession(
            { token: response.access_token, user: response.user },
            account.password
          );
          return;
        }

        // 3) Khong con gi -> nho nguoi dung dang nhap lai tai khoan do
        Alert.alert(
          "Phiên đã hết hạn",
          `Tài khoản ${account.username} cần đăng nhập lại một lần.`,
          [
            { text: "Để sau", style: "cancel" },
            { text: "Đăng nhập", onPress: () => setAddingAccount(true) },
          ]
        );
      } catch (error) {
        Alert.alert("Không chuyển được tài khoản", normalizeApiError(error));
      } finally {
        setSwitchingAccount(null);
      }
    },
    [session, applySession]
  );

  const handleForgetAccount = useCallback(
    (account: SavedAccount) => {
      const current = session?.user.landsoft_username ?? session?.user.username;
      if (sameUser(current, account.username)) {
        Alert.alert("Không xóa được", "Đây là tài khoản đang dùng. Hãy chuyển sang tài khoản khác trước.");
        return;
      }
      Alert.alert("Xóa tài khoản đã lưu?", `${account.displayName} (${account.username})`, [
        { text: "Không", style: "cancel" },
        {
          text: "Xóa",
          style: "destructive",
          onPress: () => void forgetAccount(account.username).then(setSavedAccounts),
        },
      ]);
    },
    [session]
  );

  const handleLogin = async (payload: LoginPayload) => {
    setLoginLoading(true);
    try {
      const requestedApiBaseUrl = await persistApiBaseUrl(apiBaseUrlInput);
      let response;
      try {
        response = await login(payload);
      } catch (error) {
        // BUG FIX: only retry with emulator URL when actually running on an emulator
        const shouldRetryOnEmulator =
          __DEV__ &&
          Boolean(EMULATOR_API_BASE_URL) &&
          isConnectivityFailure(normalizeApiError(error)) &&
          isAndroidEmulatorRuntime() &&
          requestedApiBaseUrl !== EMULATOR_API_BASE_URL;

        if (!shouldRetryOnEmulator) {
          throw error;
        }

        await persistApiBaseUrl(EMULATOR_API_BASE_URL);
        response = await login(payload);
      }

      // Nho tai khoan tren MAY NAY de lan sau chuyen nhanh (khong nam trong file APK)
      await applySession(
        { token: response.access_token, user: response.user },
        payload.password
      );
      setLoginConnectionFailed(false);
      setAddingAccount(false);
    } catch (error) {
      const connectionFailed = isTransientBootFailure(error);
      setLoginConnectionFailed(connectionFailed);
      if (!connectionFailed) {
        Alert.alert("Đăng nhập thất bại", normalizeApiError(error));
      }
    } finally {
      setLoginLoading(false);
    }
  };

  const handleConnectionCode = async (code: string) => {
    const nextUrl = parseConnectionCode(code);
    await verifyHomeAppConnection(nextUrl);
    if (nextUrl !== getApiBaseUrl()) {
      // Máy chủ mới chỉ nhận thông tin đăng nhập khi người dùng đăng nhập lại.
      await AsyncStorage.setItem(LOGGED_OUT_KEY, "1");
      await AsyncStorage.multiRemove([SESSION_KEY, CREDS_KEY]);
      await clearOfflineCache();
      if (nextUrl === defaultApiBaseUrl) {
        await AsyncStorage.removeItem(CONNECTION_API_BASE_URL_KEY);
      } else {
        await AsyncStorage.setItem(CONNECTION_API_BASE_URL_KEY, nextUrl);
      }
      setApiBaseUrl(nextUrl);
      setApiBaseUrlInput(nextUrl);
      setSavedAccounts(await loadSavedAccounts());
    }
    setLoginConnectionFailed(false);
    const host = nextUrl.slice("https://".length, -"/api/v1".length);
    return `Đã kết nối ${host}. Anh có thể đăng nhập.`;
  };

  const handleReloadProperties = useCallback(async () => {
    if (!session) {
      return;
    }
    await loadProperties(session.token, filters);
  }, [filters, loadProperties, session]);

  const handleFiltersChange = useCallback((patch: Partial<PropertyFilters>) => {
    setFilters((current) => ({ ...current, ...patch }));
  }, []);

  useEffect(() => {
    if (!session) {
      return;
    }
    void refreshAuthenticatedData(session.token, filters);
  }, [refreshAuthenticatedData, session]);

  // NUT BACK CUNG CUA ANDROID: truoc day bam Back o bat ky man nao cung thoat thang app.
  // Thu tu lui: dong menu -> thoat man them tai khoan -> ve danh sach tu chi tiet can ->
  // ve man goc tu cac tab khac -> o man goc phai bam 2 lan moi thoat.
  const exitPressedAtRef = useRef(0);
  useEffect(() => {
    if (Platform.OS !== "android") {
      return;
    }
    const onHardwareBack = (): boolean => {
      if (menuOpen) {
        setMenuOpen(false);
        return true;
      }
      if (session && addingAccount) {
        setAddingAccount(false);
        return true;
      }
      if (selectedPropertyId && activeTab === "properties") {
        setSelectedPropertyId(null);
        return true;
      }
      if (session && activeTab !== HOME_TAB) {
        setSelectedPropertyId(null);
        setActiveTab(HOME_TAB);
        return true;
      }
      if (!session) {
        return false; // dang o man dang nhap -> cho thoat luon
      }
      const now = Date.now();
      if (now - exitPressedAtRef.current < EXIT_HINT_WINDOW_MS) {
        return false; // bam lan 2 -> thoat that
      }
      exitPressedAtRef.current = now;
      ToastAndroid.show("Bấm Back lần nữa để thoát HomeApp", ToastAndroid.SHORT);
      return true;
    };

    const subscription = BackHandler.addEventListener("hardwareBackPress", onHardwareBack);
    return () => subscription.remove();
  }, [activeTab, addingAccount, menuOpen, selectedPropertyId, session]);

  const handleQuickViewPhone = useCallback(
    async (landsoftId: number) => {
      if (!session) {
        return;
      }
      try {
        const detail = await fetchPropertyDetail(session.token, landsoftId);
        const ownerName = cleanDisplayText(detail.owner_name, "Chưa rõ chủ nhà");
        const phoneNumber = cleanDisplayText(detail.contact_phone, "");
        if (!phoneNumber) {
          Alert.alert("Chưa có số điện thoại", `${ownerName}\nCăn này chưa có số liên hệ.`, [
            { text: "Đóng", style: "cancel" },
            { text: "Mở hồ sơ", onPress: () => setSelectedPropertyId(landsoftId) },
          ]);
          return;
        }

        Alert.alert("Số điện thoại chủ nhà", `${ownerName}\n${phoneNumber}`, [
          { text: "Copy số", onPress: () => void Clipboard.setStringAsync(phoneNumber) },
          { text: "Mở hồ sơ", onPress: () => setSelectedPropertyId(landsoftId) },
          { text: "Đóng", style: "cancel" },
        ]);
      } catch (error) {
        Alert.alert("Không lấy được số điện thoại", normalizeApiError(error));
      }
    },
    [session]
  );

  if (booting) {
    return (
      <SafeAreaView style={styles.screenCenter}>
        <StatusBar style="dark" />
        <ActivityIndicator size="large" color="#F37021" />
        <Text style={styles.bootText}>
          {slowBoot ? "Máy chủ đang khởi động, đợi chút..." : "Đang khởi tạo app..."}
        </Text>
      </SafeAreaView>
    );
  }

  // addingAccount: them tai khoan moi ma KHONG dang xuat tai khoan dang dung
  if (!session || addingAccount) {
    return (
      <LoginScreen
        apiBaseUrlValue={apiBaseUrlInput}
        showApiSettings={__DEV__ && Boolean(EMULATOR_API_BASE_URL)}
        loading={loginLoading}
        connectionFailed={loginConnectionFailed}
        onChangeApiBaseUrl={setApiBaseUrlInput}
        onUseEmulatorApiBaseUrl={() => setApiBaseUrlInput(EMULATOR_API_BASE_URL)}
        onLogin={handleLogin}
        onConnect={session ? undefined : handleConnectionCode}
        onCancel={session ? () => setAddingAccount(false) : undefined}
      />
    );
  }

  const isPropertyDetailView = Boolean(selectedPropertyId && activeTab === "properties");

  return (
    <SafeAreaView style={styles.appShell}>
      <StatusBar style="dark" />
      {!isPropertyDetailView && activeTab !== "kingland" ? (
        <AppHeader user={session.user} title={title} onLogout={() => void handleLogout()} onMenu={() => setMenuOpen(true)} />
      ) : null}

      {selectedPropertyId && activeTab === "properties" ? (
        <PropertyDetailScreen
          token={session.token}
          propertyId={selectedPropertyId}
          lookups={lookups}
          onBack={() => setSelectedPropertyId(null)}
          onChanged={async () => {
            await loadProperties(session.token, filters);
            await loadActivity(session.token);
          }}
        />
      ) : null}

      {!selectedPropertyId && activeTab === "workspace" ? (
        <LandsoftWorkspaceScreen
          user={session.user}
          propertyTotal={propertyTotal}
          activityCount={activityItems.length}
          onOpen={(view) => {
            setSelectedPropertyId(null);
            setActiveTab(view);
          }}
        />
      ) : null}

      {!selectedPropertyId && activeTab === "properties" ? (
        <PropertyListScreen
          filters={filters}
          items={properties}
          totalCount={propertyTotal}
          lookups={lookups}
          loading={propertyLoading}
          refreshing={propertyLoading}
          loadingMore={loadingMore}
          onChangeFilter={handleFiltersChange}
          onReload={handleReloadProperties}
          onLoadMore={handleLoadMore}
          onOpenProperty={(landsoftId) => setSelectedPropertyId(landsoftId)}
          onQuickViewPhone={handleQuickViewPhone}
          onGoCreate={() => setActiveTab("create")}
        />
      ) : null}

      {activeTab === "create" ? (
        <LandsoftFormScreen
          token={session.token}
          lookups={lookups}
          draft={draft}
          savingDraft={savingDraft}
          staffName={cleanDisplayText(session.user.display_name)}
          onChangeDraft={updateDraft}
          onSubmitSuccess={async () => {
            setActiveTab("properties");
            await Promise.all([loadProperties(session.token, filters), loadActivity(session.token)]);
          }}
        />
      ) : null}

      {activeTab === "activity" ? (
        <ActivityScreen
          items={activityItems}
          loading={activityLoading}
          // BUG FIX: was () => loadActivity(...) — Promise not awaited
          onReload={async () => { await loadActivity(session.token); }}
        />
      ) : null}

      {activeTab === "callLogs" ? (
        <CallLogsScreen token={session.token} />
      ) : null}

      {activeTab === "employees" ? (
        <EmployeesScreen token={session.token} />
      ) : null}

      {activeTab === "customers" ? (
        <CustomersScreen
          token={session.token}
          onOpenProperty={(landsoftId) => {
            setActiveTab("properties");
            setSelectedPropertyId(landsoftId);
          }}
        />
      ) : null}

      {activeTab === "kingland" ? (
        <KingLandScreen
          token={session.token}
          lookups={lookups}
          onNavigate={(view) => {
            setSelectedPropertyId(null);
            setActiveTab(view);
          }}
        />
      ) : null}

      <LandsoftDrawer
        visible={menuOpen}
        activeTab={activeTab}
        user={session.user}
        onChange={(tab) => {
          setSelectedPropertyId(null);
          setActiveTab(tab);
          setMenuOpen(false);
        }}
        onClose={() => setMenuOpen(false)}
        onLogout={() => {
          setMenuOpen(false);
          void handleLogout();
        }}
        accounts={savedAccounts}
        switchingAccount={switchingAccount}
        onSwitchAccount={(account) => void handleSwitchAccount(account)}
        onAddAccount={() => {
          setMenuOpen(false);
          setAddingAccount(true);
        }}
        onForgetAccount={handleForgetAccount}
      />
    </SafeAreaView>
  );
}
