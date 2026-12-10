// Man hinh dang nhap.
import { StyleSheet } from "react-native";

export const loginStyles = StyleSheet.create({
  loginScreen: {
    flex: 1,
    backgroundColor: "#F3F6FB",
  },
  loginScrollContent: {
    flexGrow: 1,
    justifyContent: "center",
    padding: 18,
  },
  loginPanel: {
    backgroundColor: "#ffffff",
    borderRadius: 24,
    padding: 22,
    gap: 14,
    borderWidth: 1,
    borderColor: "#DCE3EE",
    shadowColor: "#17305D",
    shadowOpacity: 0.06,
    shadowRadius: 18,
    shadowOffset: { width: 0, height: 8 },
    elevation: 2,
  },
  loginTitle: {
    fontSize: 30,
    fontWeight: "800",
    color: "#17305D",
  },
  loginDescription: {
    fontSize: 15,
    lineHeight: 22,
    color: "#64748B",
  },
  loginCancelButton: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 7,
    paddingVertical: 12,
    marginTop: 10,
  },
  loginCancelText: {
    fontSize: 14,
    fontWeight: "600",
    color: "#5B6B85",
  },
  loginRecoveryToggle: {
    minHeight: 44,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 7,
  },
  loginRecoveryTitle: {
    color: "#17305D",
    fontSize: 13,
    fontWeight: "700",
    flexShrink: 1,
  },
  loginKeyPanel: {
    gap: 10,
    padding: 12,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: "#DCE3EE",
    backgroundColor: "#F3F6FB",
  },
  loginKeyHint: {
    color: "#475569",
    fontSize: 13,
    lineHeight: 19,
  },
  loginKeyError: {
    color: "#9A3412",
    fontSize: 13,
  },
  loginKeySuccess: {
    color: "#166534",
    fontSize: 13,
  },
  loginKeyActions: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    gap: 8,
  },
  loginKeyPaste: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
    paddingHorizontal: 10,
    minHeight: 44,
  },
  loginKeySubmit: {
    flexGrow: 1,
  },
});
