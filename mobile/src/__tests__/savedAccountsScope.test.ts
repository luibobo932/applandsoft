import AsyncStorage from "@react-native-async-storage/async-storage";

import { defaultApiBaseUrl, setApiBaseUrl } from "../config";
import { loadSavedAccounts, rememberAccount, seedAccounts } from "../savedAccounts";

const user = { username: "fixture-user", display_name: "Test", auth_source: "fixture" };

beforeEach(async () => {
  setApiBaseUrl(defaultApiBaseUrl);
  await AsyncStorage.clear();
});

afterEach(() => {
  setApiBaseUrl(defaultApiBaseUrl);
});

test("keeps saved credentials scoped to the HomeApp server that accepted them", async () => {
  await rememberAccount(user, "primary-token", "primary-password");

  setApiBaseUrl("https://backup.example.com/api/v1");
  expect(await loadSavedAccounts()).toEqual([]);
  expect(await seedAccounts([
    { username: user.username, password: "bundled-password", label: "Test" },
  ])).toEqual([]);
  await rememberAccount(user, "backup-token", "backup-password");

  setApiBaseUrl(defaultApiBaseUrl);
  expect(await loadSavedAccounts()).toMatchObject([{ token: "primary-token", password: "primary-password" }]);
  setApiBaseUrl("https://backup.example.com/api/v1");
  expect(await loadSavedAccounts()).toMatchObject([{ token: "backup-token", password: "backup-password" }]);
});
