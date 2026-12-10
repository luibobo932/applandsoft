import * as Clipboard from "expo-clipboard";
import React from "react";
import { act, create } from "react-test-renderer";

import { LoginScreen } from "../screens/LoginScreen";

jest.mock("expo-clipboard", () => ({ getStringAsync: jest.fn() }));
jest.mock("@expo/vector-icons", () => ({ Feather: () => null }));
jest.mock("expo-status-bar", () => ({ StatusBar: () => null }));
jest.mock("react-native", () => {
  const descriptors = Object.getOwnPropertyDescriptors(jest.requireActual("react-native"));
  for (const name of ["Pressable", "SafeAreaView", "ScrollView", "Text", "TextInput", "View"]) {
    descriptors[name] = { enumerable: true, value: name };
  }
  return Object.defineProperties({}, descriptors);
});
jest.mock("../components/shared", () => ({
  Field: ({ children }) => children,
}));
jest.mock("../styles", () => ({ styles: {} }));

const recoveryLabel = "Mã kết nối";
const action = (tree, label) =>
  tree.root.findAll(
    (item) => item.props.accessibilityLabel === label && typeof item.props.onPress === "function"
  )[0];

test("opens recovery after connection failure and uses a pasted connection code without submitting a login", async () => {
  jest.useRealTimers();
  const oldActEnvironment = global.IS_REACT_ACT_ENVIRONMENT;
  global.IS_REACT_ACT_ENVIRONMENT = true;
  const onLogin = jest.fn().mockResolvedValue(undefined);
  const onConnect = jest.fn().mockResolvedValue("Đã kết nối");
  const props = {
    apiBaseUrlValue: "",
    showApiSettings: false,
    loading: false,
    onChangeApiBaseUrl: jest.fn(),
    onUseEmulatorApiBaseUrl: jest.fn(),
    onLogin,
    onConnect,
  };
  let tree;
  try {
    act(() => {
      tree = create(<LoginScreen {...props} connectionFailed={false} />);
    });
    expect(tree.root.findAllByProps({ accessibilityLabel: recoveryLabel })).toHaveLength(0);

    act(() => {
      tree.update(<LoginScreen {...props} connectionFailed />);
    });
    const keyField = () => tree.root.findAllByProps({ accessibilityLabel: recoveryLabel })[0];
    expect(keyField().props.secureTextEntry).toBe(true);

    Clipboard.getStringAsync.mockResolvedValue(" https://homeapp.example.com/api/v1\n");
    await act(async () => action(tree, "Dán mã").props.onPress());
    expect(keyField().props.value).toBe("https://homeapp.example.com/api/v1");
    expect(onLogin).not.toHaveBeenCalled();

    expect(onConnect).not.toHaveBeenCalled();
    await act(async () => action(tree, "Kiểm tra và kết nối").props.onPress());
    expect(onConnect).toHaveBeenCalledWith("https://homeapp.example.com/api/v1");
    expect(onLogin).not.toHaveBeenCalled();
  } finally {
    if (tree) act(() => tree.unmount());
    global.IS_REACT_ACT_ENVIRONMENT = oldActEnvironment;
  }
}, 15000);
