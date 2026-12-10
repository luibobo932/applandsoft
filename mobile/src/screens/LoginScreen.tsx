import { Feather } from "@expo/vector-icons";
import * as Clipboard from "expo-clipboard";
import { StatusBar } from "expo-status-bar";
import { useEffect, useState } from "react";
import { Pressable, SafeAreaView, ScrollView, Text, TextInput, View } from "react-native";

import { Field } from "../components/shared";
import { styles } from "../styles";
import { LoginPayload } from "../types";

export function LoginScreen({
  apiBaseUrlValue,
  showApiSettings,
  loading,
  connectionFailed,
  onChangeApiBaseUrl,
  onUseEmulatorApiBaseUrl,
  onLogin,
  onCancel,
}: {
  apiBaseUrlValue: string;
  showApiSettings: boolean;
  loading: boolean;
  connectionFailed: boolean;
  onChangeApiBaseUrl: (value: string) => void;
  onUseEmulatorApiBaseUrl: () => void;
  onLogin: (payload: LoginPayload) => Promise<void>;
  /** Co gia tri khi dang THEM tai khoan (van con tai khoan dang dung) */
  onCancel?: () => void;
}) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showKey, setShowKey] = useState(connectionFailed);
  const [loginKey, setLoginKey] = useState("");
  const [keyError, setKeyError] = useState("");

  useEffect(() => {
    if (connectionFailed) setShowKey(true);
  }, [connectionFailed]);

  const updateKey = (value: string) => {
    setLoginKey(value);
    setKeyError("");
  };

  const pasteKey = async () => {
    try {
      const value = (await Clipboard.getStringAsync()).trim();
      if (value) updateKey(value);
      else setKeyError("Anh sao chép mã rồi bấm Dán mã nhé.");
    } catch {
      setKeyError("Anh có thể nhấn giữ trong ô để dán mã.");
    }
  };

  const loginWithKey = async () => {
    if (!username.trim() || !loginKey.trim()) {
      setKeyError("Anh nhập tên đăng nhập và dán mã key trước nhé.");
      return;
    }
    setKeyError("");
    await onLogin({ username: username.trim(), password: loginKey.trim() });
  };

  return (
    <SafeAreaView style={styles.loginScreen}>
      <StatusBar style="dark" />
      <ScrollView contentContainerStyle={styles.loginScrollContent} keyboardShouldPersistTaps="handled">
        <View style={styles.loginPanel}>
          <Text style={styles.loginTitle}>HomeApp</Text>
          <Text style={styles.loginDescription}>
            App Android để xem kho nhà và nhập nhà mới trực tiếp qua hệ thống cloud.
          </Text>
          {showApiSettings ? <Field label="API backend">
            <TextInput
              style={styles.input}
              autoCapitalize="none"
              autoCorrect={false}
              value={apiBaseUrlValue}
              onChangeText={onChangeApiBaseUrl}
              placeholder="https://.../api/v1"
            />
            <View style={styles.apiPresetRow}>
              <Pressable style={styles.apiPresetButtonPrimary} onPress={onUseEmulatorApiBaseUrl}>
                <Feather name="monitor" size={15} color="#17305D" />
                <Text style={styles.apiPresetButtonPrimaryText}>Máy này</Text>
              </Pressable>
              <View style={styles.apiPresetHint}>
                <Feather name="info" size={14} color="#7C8BA1" />
                <Text style={styles.apiPresetHintText}>
                  Nếu đang test trên emulator Android, bấm nút này để dùng backend đang chạy trên laptop.
                </Text>
              </View>
            </View>
          </Field> : null}
          <Field label="Tên đăng nhập">
            <TextInput
              style={styles.input}
              autoCapitalize="none"
              value={username}
              onChangeText={setUsername}
              placeholder="Nhập username"
            />
          </Field>
          <Field label="Mật khẩu">
            <TextInput
              style={styles.input}
              secureTextEntry
              value={password}
              onChangeText={setPassword}
              placeholder="Nhập mật khẩu"
            />
          </Field>
          <Pressable
            style={[styles.primaryButton, loading && styles.buttonDisabled]}
            disabled={loading}
            onPress={() => onLogin({ username: username.trim(), password })}
          >
            <Text style={styles.primaryButtonText}>{loading ? "Đang đăng nhập..." : "Đăng nhập"}</Text>
          </Pressable>
          <Pressable
            style={styles.loginRecoveryToggle}
            accessibilityRole="button"
            accessibilityState={{ expanded: showKey }}
            onPress={() => setShowKey((visible) => !visible)}
          >
            <Feather name="key" size={16} color="#17305D" />
            <Text style={styles.loginRecoveryTitle}>Không kết nối được? Nhập mã key</Text>
            <Feather name={showKey ? "chevron-up" : "chevron-down"} size={17} color="#17305D" />
          </Pressable>
          {showKey ? (
            <View style={styles.loginKeyPanel}>
              {connectionFailed ? (
                <Text style={styles.loginKeyHint} accessibilityLiveRegion="polite">
                  Máy chủ chưa phản hồi. Anh có thể dán mã đăng nhập và thử lại.
                </Text>
              ) : null}
              <Field label="Mã key đăng nhập">
                <TextInput
                  accessibilityLabel="Mã key đăng nhập"
                  style={styles.input}
                  autoCapitalize="none"
                  autoCorrect={false}
                  secureTextEntry
                  editable={!loading}
                  value={loginKey}
                  onChangeText={updateKey}
                  placeholder="Dán mã key vào đây"
                />
              </Field>
              {keyError ? (
                <Text style={styles.loginKeyError} accessibilityLiveRegion="polite">
                  {keyError}
                </Text>
              ) : null}
              <View style={styles.loginKeyActions}>
                <Pressable
                  style={styles.loginKeyPaste}
                  accessibilityRole="button"
                  accessibilityLabel="Dán mã"
                  disabled={loading}
                  onPress={() => void pasteKey()}
                >
                  <Feather name="clipboard" size={15} color="#17305D" />
                  <Text style={styles.loginRecoveryTitle}>Dán mã</Text>
                </Pressable>
                <Pressable
                  style={[styles.primaryButton, styles.loginKeySubmit, loading && styles.buttonDisabled]}
                  accessibilityRole="button"
                  accessibilityLabel="Đăng nhập bằng mã"
                  disabled={loading}
                  onPress={() => void loginWithKey()}
                >
                  <Text style={styles.primaryButtonText}>Đăng nhập bằng mã</Text>
                </Pressable>
              </View>
            </View>
          ) : null}
          {onCancel ? (
            <Pressable style={styles.loginCancelButton} disabled={loading} onPress={onCancel}>
              <Feather name="arrow-left" size={15} color="#5B6B85" />
              <Text style={styles.loginCancelText}>Quay lại tài khoản đang dùng</Text>
            </Pressable>
          ) : null}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}
